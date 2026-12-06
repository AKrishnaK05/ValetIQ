import 'dart:async';
import 'package:flutter/material.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import '../../core/location/location_service.dart';
import '../../core/media/media_capture_service.dart';
import '../../design_system/crew_components.dart';
import '../../design_system/valet_theme.dart';
import '../../models/crew_models.dart';
import '../../services/api_client.dart';
import '../tasks/crew_task_detail_screen.dart';

class CrewDashboardScreen extends StatefulWidget {
  const CrewDashboardScreen({
    super.key,
    required this.api,
    required this.locationService,
    required this.mediaService,
    required this.onLogout,
    required this.isDark,
    required this.onToggleTheme,
  });

  final ValetApiClient api;
  final CrewLocationService locationService;
  final CrewMediaCaptureService mediaService;
  final VoidCallback onLogout;
  final bool isDark;
  final VoidCallback onToggleTheme;

  @override
  State<CrewDashboardScreen> createState() => _CrewDashboardScreenState();
}

class _CrewDashboardScreenState extends State<CrewDashboardScreen> with WidgetsBindingObserver {
  int _tabIndex = 0;
  List<CrewAssignment> _assignments = [];
  Map<String, dynamic>? _metrics;
  String _availability = 'AVAILABLE';
  bool _loading = true;
  bool _busyAction = false;

  bool _wsConnected = false;
  CrewSyncState _syncState = CrewSyncState.synced;
  DateTime? _lastSyncedAt;
  String? _statusError;

  CrewGpsPermissionState _gpsPermission = CrewGpsPermissionState.denied;
  CrewLocationSnapshot? _lastPosition;
  bool _trackingActive = false;

  WebSocketChannel? _ws;
  Timer? _wsRetryTimer;
  Timer? _gpsTimer;
  int _wsAttempt = 0;
  bool _disposed = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _checkGpsStatus();
    _loadData();
    _connectWs();
  }

  @override
  void dispose() {
    _disposed = true;
    WidgetsBinding.instance.removeObserver(this);
    _wsRetryTimer?.cancel();
    _ws?.sink.close();
    _gpsTimer?.cancel();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && !_disposed) {
      _loadData();
      if (!_wsConnected) _connectWs();
    }
  }

  Future<void> _checkGpsStatus() async {
    final perm = await widget.locationService.checkStatus();
    if (!mounted) return;
    setState(() => _gpsPermission = perm);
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
      if (mounted) setState(() => _wsConnected = true);
      _ws!.stream.listen(
        (_) => _loadData(),
        onDone: _handleWsClose,
        onError: (_) => _handleWsClose(),
      );
    } on ValetApiException catch (e) {
      if (e.isUnauthorized && mounted) {
        await widget.api.logout();
        widget.onLogout();
        return;
      }
      _handleWsClose();
    } catch (_) {
      _handleWsClose();
    }
  }

  void _handleWsClose() {
    if (_disposed) return;
    if (mounted) setState(() => _wsConnected = false);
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

  void _syncGpsLoop(bool activeTrip) {
    _gpsTimer?.cancel();
    _trackingActive = activeTrip;
    if (!activeTrip || _gpsPermission != CrewGpsPermissionState.granted) return;

    Future<void> sendSample() async {
      final pos = await widget.locationService.getCurrentPosition();
      if (pos == null || _disposed) return;
      if (mounted) setState(() => _lastPosition = pos);
      try {
        await widget.api.sendActiveLocation(pos.latitude, pos.longitude);
      } catch (_) {}
    }

    unawaited(sendSample());
    _gpsTimer = Timer.periodic(const Duration(seconds: 12), (_) => unawaited(sendSample()));
  }

  Future<void> _loadData() async {
    try {
      final results = await Future.wait([
        widget.api.getMyAssignments(),
        widget.api.getMyMetrics(),
      ]);
      if (!mounted) return;
      final rawList = results[0] as List<dynamic>;
      final metrics = results[1] as Map<String, dynamic>;
      final parsed = rawList.map((e) => CrewAssignment.fromJson(e as Map<String, dynamic>)).toList();

      // Hydrate authoritative vehicle plate/model/bay from GET /sessions/{id}
      final hydrated = await Future.wait(
        parsed.asMap().entries.map((entry) async {
          final task = entry.value;
          if (entry.key >= 5) return task;
          try {
            final rawSession = await widget.api.getSession(task.sessionId);
            return task.copyWithSession(CrewSession.fromJson(rawSession));
          } catch (_) {
            return task;
          }
        }),
      );
      if (!mounted) return;

      setState(() {
        _assignments = hydrated;
        _metrics = metrics;
        _availability = (metrics['availability_status'] as String?) ?? _availability;
        _syncState = CrewSyncState.synced;
        _lastSyncedAt = DateTime.now();
        _statusError = null;
        _loading = false;
      });
      _syncGpsLoop(metrics['gps_tracking_active'] == true);
    } on ValetApiException catch (e) {
      if (e.isUnauthorized && mounted) {
        await widget.api.logout();
        widget.onLogout();
        return;
      }
      if (!mounted) return;
      setState(() {
        _syncState = CrewSyncState.failed;
        _statusError = e.message;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _syncState = CrewSyncState.failed;
        _statusError = 'Offline or unreachable. Showing last confirmed state.';
        _loading = false;
      });
    }
  }

  Future<void> _changeAvailability(String nextStatus) async {
    setState(() => _busyAction = true);
    try {
      await widget.api.updateStatus(nextStatus);
      if (!mounted) return;
      setState(() => _availability = nextStatus);
      await _loadData();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    } finally {
      if (mounted) setState(() => _busyAction = false);
    }
  }

  Future<void> _openTask(CrewAssignment task) async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => CrewTaskDetailScreen(
          api: widget.api,
          mediaService: widget.mediaService,
          assignment: task,
          wsConnected: _wsConnected,
        ),
      ),
    );
    _loadData();
  }

  Future<void> _acceptAndOpen(CrewAssignment task) async {
    setState(() => _busyAction = true);
    try {
      await widget.api.respondAssignment(task.assignmentId, accept: true);
      await _loadData();
      if (!mounted) return;
      final refreshed = _assignments.firstWhere(
        (a) => a.assignmentId == task.assignmentId,
        orElse: () => task.copyWithStatus('ACCEPTED'),
      );
      await _openTask(refreshed);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.toString().replaceFirst('Exception: ', ''))),
      );
    } finally {
      if (mounted) setState(() => _busyAction = false);
    }
  }

  String _formatSyncAge() {
    if (_lastSyncedAt == null) return 'Not synced';
    final secs = DateTime.now().difference(_lastSyncedAt!).inSeconds;
    if (secs < 5) return 'Just now';
    return '${secs}s ago';
  }

  GpsTrackingDisplayState _gpsDisplayState() {
    if (_gpsPermission != CrewGpsPermissionState.granted) {
      return GpsTrackingDisplayState.permissionNeeded;
    }
    if (!_trackingActive) {
      return GpsTrackingDisplayState.paused;
    }
    final hasActiveTrip = _assignments.any((a) => a.isActiveTrip);
    return hasActiveTrip
        ? GpsTrackingDisplayState.activeTransit
        : GpsTrackingDisplayState.dispatchStandby;
  }

  @override
  Widget build(BuildContext context) {
    final isDark = widget.isDark;
    final nextTask = _assignments.isNotEmpty ? _assignments.first : null;
    final queued = _assignments.length > 1 ? _assignments.sublist(1) : <CrewAssignment>[];
    final isOfflineState = _syncState == CrewSyncState.failed;

    return Scaffold(
      appBar: AppBar(
        title: const Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            ValetBrandMark(size: 26),
            SizedBox(width: 10),
            Flexible(
              child: Text(
                'ValetIQ Crew',
                overflow: TextOverflow.ellipsis,
                style: TextStyle(fontWeight: FontWeight.w800),
              ),
            ),
          ],
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 10),
            child: ConnectivityBadge(online: _wsConnected && !isOfflineState),
          ),
          IconButton(
            tooltip: widget.isDark ? 'Switch to Daylight theme' : 'Switch to Nighttime theme',
            onPressed: widget.onToggleTheme,
            icon: Icon(widget.isDark ? Icons.wb_sunny_outlined : Icons.nightlight_round),
          ),
          IconButton(
            tooltip: 'Refresh tasks',
            onPressed: _loadData,
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            tooltip: 'Sign out',
            onPressed: () async {
              final ok = await CrewConfirmDialog.show(
                context,
                title: 'Sign Out?',
                message: 'You will stop receiving live valet dispatch updates on this device.',
                confirmLabel: 'Sign Out',
              );
              if (!ok) return;
              _gpsTimer?.cancel();
              _wsRetryTimer?.cancel();
              await _ws?.sink.close();
              await widget.api.logout();
              widget.onLogout();
            },
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: SafeArea(
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _tabIndex == 0
                ? RefreshIndicator(
                    onRefresh: _loadData,
                    child: ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        if (_statusError != null)
                          Container(
                            padding: const EdgeInsets.all(12),
                            margin: const EdgeInsets.only(bottom: 12),
                            decoration: BoxDecoration(
                              color: ValetPalette.warning.withValues(alpha: 0.16),
                              borderRadius: BorderRadius.circular(10),
                              border: Border.all(color: ValetPalette.warning.withValues(alpha: 0.5)),
                            ),
                            child: Text(
                              _statusError!,
                              style: TextStyle(
                                fontWeight: FontWeight.w600,
                                color: isDark
                                    ? ValetPalette.warningTextNight
                                    : ValetPalette.warningTextDay,
                              ),
                            ),
                          ),
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(14),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    SyncStatusBadge(state: _syncState),
                                    Text('Updated ${_formatSyncAge()}', style: const TextStyle(fontSize: 12)),
                                  ],
                                ),
                                const SizedBox(height: 10),
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    Expanded(child: GpsPermissionBadge(state: _gpsDisplayState())),
                                    if (_gpsPermission != CrewGpsPermissionState.granted)
                                      TextButton(
                                        onPressed: () async {
                                          final next = await widget.locationService.requestPermission();
                                          if (mounted) setState(() => _gpsPermission = next);
                                        },
                                        child: const Text('Enable GPS'),
                                      ),
                                  ],
                                ),
                                if (_lastPosition != null && _trackingActive)
                                  Text(
                                    'Position freshness: ${DateTime.now().difference(_lastPosition!.capturedAt).inSeconds}s ago (±${_lastPosition!.accuracyMeters.round()}m)',
                                    style: const TextStyle(fontSize: 11.5),
                                  ),
                                const SizedBox(height: 10),
                                InspectionPresetChips(
                                  options: const ['AVAILABLE', 'ON_BREAK', 'OFF_DUTY'],
                                  selected: _availability,
                                  labelBuilder: formatAvailabilityLabel,
                                  enabled: !_busyAction && !isOfflineState,
                                  onSelected: (val) {
                                    if (!_busyAction && !isOfflineState && val != _availability) {
                                      _changeAvailability(val);
                                    }
                                  },
                                ),
                                if (isOfflineState) ...[
                                  const SizedBox(height: 6),
                                  Text(
                                    'Reconnect to update availability.',
                                    style: TextStyle(
                                      fontSize: 11.5,
                                      fontWeight: FontWeight.w600,
                                      color: isDark ? ValetPalette.nightMuted : ValetPalette.dayMuted,
                                    ),
                                  ),
                                ],
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(height: 14),
                        if (nextTask == null)
                          Card(
                            child: Padding(
                              padding: const EdgeInsets.all(24),
                              child: Column(
                                children: [
                                  Icon(
                                    isOfflineState ? Icons.cloud_off_outlined : Icons.check_circle_outline,
                                    size: 42,
                                  ),
                                  const SizedBox(height: 10),
                                  Text(
                                    isOfflineState
                                        ? 'Last confirmed: No active tasks'
                                        : 'No Active Tasks',
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    isOfflineState
                                        ? 'Reconnect to check for new assignments.'
                                        : 'New collection or retrieval tasks will appear automatically.',
                                    textAlign: TextAlign.center,
                                  ),
                                ],
                              ),
                            ),
                          )
                        else ...[
                          TaskSummaryCard(
                            priorityLabel:
                                '${formatAssignmentTypeLabel(nextTask.assignmentType)} · ${formatSessionStatusLabel(nextTask.sessionStatus ?? nextTask.assignmentStatus)}',
                            registrationNumber: (nextTask.registrationNumber?.isNotEmpty ?? false)
                                ? nextTask.registrationNumber!
                                : 'Plate unavailable',
                            vehicleModel: [
                              nextTask.vehicleModel ?? 'Vehicle details pending',
                              if (nextTask.vehicleColor != null && nextTask.vehicleColor!.isNotEmpty)
                                nextTask.vehicleColor!,
                            ].join(' · '),
                            ticketCode: nextTask.ticketCode,
                            guidance: crewTaskGuidance(
                              mapCrewTaskPhase(
                                sessionStatus: nextTask.sessionStatus ??
                                    (nextTask.assignmentType == 'RETRIEVAL' ? 'RETRIEVAL_REQUESTED' : 'REQUESTED'),
                                assignmentType: nextTask.assignmentType,
                                assignmentStatus: nextTask.assignmentStatus,
                              ),
                              nextTask.parkingLocation,
                            ),
                          ),
                          const SizedBox(height: 12),
                          PrimaryTaskButton(
                            label: isOfflineState
                                ? 'Reconnect to Continue'
                                : (nextTask.assignmentStatus == 'ASSIGNED'
                                    ? 'Accept ${formatAssignmentTypeLabel(nextTask.assignmentType)} Task'
                                    : 'Continue ${formatAssignmentTypeLabel(nextTask.assignmentType)}'),
                            isWarning: nextTask.assignmentType == 'RETRIEVAL',
                            isLoading: _busyAction,
                            onPressed: isOfflineState
                                ? null
                                : () {
                                    if (nextTask.assignmentStatus == 'ASSIGNED') {
                                      _acceptAndOpen(nextTask);
                                    } else {
                                      _openTask(nextTask);
                                    }
                                  },
                          ),
                        ],
                        if (queued.isNotEmpty) ...[
                          const SizedBox(height: 18),
                          Text(
                            'Up next in queue (${queued.length})',
                            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w800),
                          ),
                          const SizedBox(height: 8),
                          ...queued.map(
                            (q) => Card(
                              child: ListTile(
                                title: Text(
                                  '${q.registrationNumber ?? 'Plate unavailable'} · ${q.ticketCode}',
                                  overflow: TextOverflow.ellipsis,
                                ),
                                subtitle: Text(
                                  '${formatAssignmentTypeLabel(q.assignmentType)} · ${formatAssignmentStatusLabel(q.assignmentStatus)}',
                                ),
                                trailing: const Icon(Icons.chevron_right),
                                onTap: () => _openTask(q),
                              ),
                            ),
                          ),
                        ],
                      ],
                    ),
                  )
                : ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      Card(
                        child: Padding(
                          padding: const EdgeInsets.all(18),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Text('Shift Summary', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
                              const SizedBox(height: 12),
                              Text('Availability: ${formatAvailabilityLabel(_availability)}'),
                              const SizedBox(height: 6),
                              Text('Completed assignments: ${_metrics?['completed_assignments'] ?? 0}'),
                              const SizedBox(height: 6),
                              Text('Active queue: ${_metrics?['active_assignment_count'] ?? _assignments.length}'),
                              const SizedBox(height: 6),
                              Text(
                                'Transit GPS: ${_trackingActive ? (_assignments.any((a) => a.isActiveTrip) ? 'Active transit' : 'Dispatch standby') : 'Paused (at rest)'}',
                              ),
                            ],
                          ),
                        ),
                      ),
                    ],
                  ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (i) => setState(() => _tabIndex = i),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.assignment_outlined), label: 'Next Task'),
          NavigationDestination(icon: Icon(Icons.analytics_outlined), label: 'Shift Metrics'),
        ],
      ),
    );
  }
}
