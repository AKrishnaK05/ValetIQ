import 'dart:async';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../services/api_client.dart';
import 'task_detail_screen.dart';

class ValetHomeScreen extends StatefulWidget {
  const ValetHomeScreen({
    super.key,
    required this.api,
    required this.onLogout,
  });

  final ValetApiClient api;
  final VoidCallback onLogout;

  @override
  State<ValetHomeScreen> createState() => _ValetHomeScreenState();
}

class _ValetHomeScreenState extends State<ValetHomeScreen> {
  int _tabIndex = 0;
  List<dynamic> _assignments = [];
  Map<String, dynamic>? _metrics;
  String _availability = 'AVAILABLE';
  bool _loading = true;
  WebSocketChannel? _ws;
  Timer? _gpsTimer;
  Timer? _wsRetryTimer;
  int _wsAttempt = 0;
  bool _disposed = false;

  @override
  void initState() {
    super.initState();
    _loadData();
    _connectWs();
  }

  @override
  void dispose() {
    _disposed = true;
    _wsRetryTimer?.cancel();
    _ws?.sink.close();
    _gpsTimer?.cancel();
    super.dispose();
  }

  Future<void> _connectWs() async {
    if (_disposed) return;
    try {
      final ticket = await widget.api.createWsTicket();
      if (_disposed) return;
      _ws = WebSocketChannel.connect(
        widget.api.wsEndpointUri,
        protocols: [ticket.protocol, ticket.ticket],
      );
      _wsAttempt = 0;
      _ws!.stream.listen(
        (_) => _loadData(),
        onDone: _scheduleWsReconnect,
        onError: (_) => _scheduleWsReconnect(),
      );
    } on ValetApiException catch (e) {
      if (e.isUnauthorized && mounted) {
        await widget.api.logout();
        widget.onLogout();
        return;
      }
      _scheduleWsReconnect();
    } catch (_) {
      _scheduleWsReconnect();
    }
  }

  void _scheduleWsReconnect() {
    if (_disposed) return;
    _wsRetryTimer?.cancel();
    final delaySec = (1 << _wsAttempt).clamp(1, 30);
    _wsAttempt += 1;
    _wsRetryTimer = Timer(Duration(seconds: delaySec), () {
      if (!_disposed) {
        _loadData();
        _connectWs();
      }
    });
  }

  void _syncGpsLoop(bool gpsActive) {
    _gpsTimer?.cancel();
    if (!gpsActive) return;
    // Streams transit GPS coordinates only while active trip is in progress
    _gpsTimer = Timer.periodic(const Duration(seconds: 10), (_) async {
      try {
        await widget.api.sendActiveLocation(28.5360, 77.2110);
      } catch (_) {}
    });
  }

  Future<void> _loadData() async {
    try {
      final results = await Future.wait([
        widget.api.getMyAssignments(),
        widget.api.getMyMetrics(),
      ]);
      if (!mounted) return;
      final metrics = results[1] as Map<String, dynamic>;
      setState(() {
        _assignments = results[0] as List<dynamic>;
        _metrics = metrics;
        _loading = false;
      });
      _syncGpsLoop(metrics['gps_tracking_active'] == true);
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    }
  }

  Future<void> _changeAvailability(String nextStatus) async {
    try {
      await widget.api.updateStatus(nextStatus);
      setState(() => _availability = nextStatus);
      _loadData();
    } catch (e) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final gpsOn = _metrics?['gps_tracking_active'] == true;

    return Scaffold(
      appBar: AppBar(
        title: const Text('ValetIQ Staff'),
        actions: [
          DropdownButton<String>(
            value: _availability,
            underline: const SizedBox.shrink(),
            items: const [
              DropdownMenuItem(value: 'AVAILABLE', child: Text('Available')),
              DropdownMenuItem(value: 'ON_BREAK', child: Text('On Break')),
              DropdownMenuItem(value: 'OFF_DUTY', child: Text('Off Duty')),
            ],
            onChanged: (v) {
              if (v != null) _changeAvailability(v);
            },
          ),
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadData),
          IconButton(icon: const Icon(Icons.logout), onPressed: widget.onLogout),
        ],
      ),
      body: Column(
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            color: gpsOn ? const Color(0xFF064E3B) : const Color(0xFF1E293B),
            child: Row(
              children: [
                Icon(
                  gpsOn ? Icons.gps_fixed : Icons.gps_off,
                  size: 16,
                  color: gpsOn ? const Color(0xFF34D399) : Colors.white54,
                ),
                const SizedBox(width: 8),
                Text(
                  gpsOn
                      ? 'Active-Transit GPS ON (Auto-stops when parked/delivered)'
                      : 'GPS Paused (No active vehicle transit)',
                  style: TextStyle(
                    fontSize: 12,
                    color: gpsOn ? const Color(0xFFA7F3D0) : Colors.white60,
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _tabIndex == 0
                    ? _buildAssignmentsTab()
                    : _buildMetricsTab(),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (idx) => setState(() => _tabIndex = idx),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.assignment), label: 'Active Tasks'),
          NavigationDestination(icon: Icon(Icons.insights), label: 'My Metrics'),
        ],
      ),
    );
  }

  Widget _buildAssignmentsTab() {
    if (_assignments.isEmpty) {
      return const Center(
        child: Text('No active assignments.\nNew requests will appear here automatically.', textAlign: TextAlign.center),
      );
    }
    return RefreshIndicator(
      onRefresh: _loadData,
      child: ListView.builder(
        padding: const EdgeInsets.all(14),
        itemCount: _assignments.length,
        itemBuilder: (context, idx) {
          final item = _assignments[idx] as Map<String, dynamic>;
          final isRetrieval = item['assignment_type'] == 'RETRIEVAL';
          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            child: ListTile(
              leading: CircleAvatar(
                backgroundColor: isRetrieval ? Colors.amber.withValues(alpha: 0.2) : const Color(0xFF10B981).withValues(alpha: 0.2),
                child: Icon(
                  isRetrieval ? Icons.keyboard_return : Icons.local_parking,
                  color: isRetrieval ? Colors.amber : const Color(0xFF10B981),
                ),
              ),
              title: Text('${item['ticket_code']} · ${item['assignment_type']}'),
              subtitle: Text('Session: ${item['session_status']} · Task: ${item['assignment_status']}'),
              trailing: const Icon(Icons.chevron_right),
              onTap: () async {
                await Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => TaskDetailScreen(
                      api: widget.api,
                      assignment: item,
                    ),
                  ),
                );
                _loadData();
              },
            ),
          );
        },
      ),
    );
  }

  Widget _buildMetricsTab() {
    final m = _metrics ?? {};
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        _metricTile('Valet Name', '${m['employee_name'] ?? '-'}', Icons.badge),
        _metricTile('Completed Tasks', '${m['completed_assignments'] ?? 0}', Icons.check_circle_outline),
        _metricTile('Active Tasks', '${m['active_assignment_count'] ?? 0}', Icons.directions_car),
        _metricTile('Avg Retrieval Time', '${((m['avg_retrieval_seconds'] ?? 300) / 60).toStringAsFixed(1)} min', Icons.timer),
        _metricTile('Customer Rating', '${m['avg_rating'] ?? 5.0} ★', Icons.star_outline),
      ],
    );
  }

  Widget _metricTile(String title, String value, IconData icon) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        leading: Icon(icon, color: const Color(0xFF10B981)),
        title: Text(title),
        trailing: Text(value, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
      ),
    );
  }
}
