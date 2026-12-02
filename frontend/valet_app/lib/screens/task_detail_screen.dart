import 'package:flutter/material.dart';
import '../services/api_client.dart';

class TaskDetailScreen extends StatefulWidget {
  const TaskDetailScreen({
    super.key,
    required this.api,
    required this.assignment,
  });

  final ValetApiClient api;
  final Map<String, dynamic> assignment;

  @override
  State<TaskDetailScreen> createState() => _TaskDetailScreenState();
}

class _TaskDetailScreenState extends State<TaskDetailScreen> {
  Map<String, dynamic>? _session;
  bool _loading = true;
  bool _submitting = false;

  // Collection inspection fields
  final _fuelCtrl = TextEditingController(text: '75');
  final _damageNotesCtrl = TextEditingController();
  bool _damageFlag = false;

  // Handover OTP field
  final _otpCtrl = TextEditingController();

  @override
  void initState() {
    super.initState();
    _loadSession();
  }

  Future<void> _loadSession() async {
    try {
      final data = await widget.api.getSession(widget.assignment['session_id'] as String);
      if (!mounted) return;
      setState(() {
        _session = data;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      _showMsg(e.toString());
    }
  }

  void _showMsg(String msg) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(msg.replaceFirst('Exception: ', ''))),
    );
  }

  Future<void> _runAction(Future<void> Function() fn) async {
    setState(() => _submitting = true);
    try {
      await fn();
      await _loadSession();
    } catch (e) {
      _showMsg(e.toString());
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = _session;
    final status = s?['session_status'] as String? ?? '';
    final loc = s?['parking_location'] as Map<String, dynamic>?;

    return Scaffold(
      appBar: AppBar(title: Text(widget.assignment['ticket_code'] as String? ?? 'Task Detail')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Ticket: ${s?['ticket_code']}', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
                        const SizedBox(height: 6),
                        Text('Vehicle: ${s?['vehicle_model'] ?? '-'} (${s?['registration_number'] ?? '-'})'),
                        Text('Customer: ${s?['customer_name'] ?? 'Guest'} (${s?['customer_phone'] ?? '-'})'),
                        const SizedBox(height: 8),
                        Chip(label: Text('Status: $status')),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                if (loc != null)
                  Card(
                    color: const Color(0xFF064E3B),
                    child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Assigned Remote Parking Slot', style: TextStyle(fontWeight: FontWeight.bold)),
                          const SizedBox(height: 6),
                          Text('${loc['facility_name']}'),
                          Text('${loc['zone']} · ${loc['row']} · Slot ${loc['slot_number']}'),
                        ],
                      ),
                    ),
                  ),
                const SizedBox(height: 16),
                if (widget.assignment['assignment_status'] == 'ASSIGNED')
                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: _submitting
                              ? null
                              : () => _runAction(() async {
                                    await widget.api.respondAssignment(widget.assignment['assignment_id'] as String, accept: false, reason: 'Busy');
                                    if (mounted) Navigator.of(context).pop();
                                  }),
                          child: const Text('Reject'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: FilledButton(
                          onPressed: _submitting
                              ? null
                              : () => _runAction(() async {
                                    await widget.api.respondAssignment(widget.assignment['assignment_id'] as String, accept: true);
                                    widget.assignment['assignment_status'] = 'ACCEPTED';
                                  }),
                          child: const Text('Accept Task'),
                        ),
                      ),
                    ],
                  ),
                const SizedBox(height: 16),
                if (status == 'REQUESTED' || status == 'COLLECTION_ASSIGNED') _buildCollectionForm(s!['session_id'] as String),
                if (status == 'PARKING_ASSIGNED')
                  FilledButton.icon(
                    icon: const Icon(Icons.local_parking),
                    label: const Text('Confirm Vehicle Parked'),
                    onPressed: _submitting
                        ? null
                        : () => _runAction(() async {
                              await widget.api.confirmParked(s!['session_id'] as String);
                              _showMsg('Parked confirmed & WhatsApp notification sent!');
                            }),
                  ),
                if (status == 'RETRIEVAL_REQUESTED' || status == 'RETRIEVAL_ASSIGNED' || status == 'RETRIEVING')
                  _buildRetrievalControls(s!['session_id'] as String, status),
                if (status == 'READY_FOR_PICKUP') _buildOtpHandover(s!['session_id'] as String),
                if (status == 'COMPLETED')
                  const Card(
                    child: Padding(
                      padding: EdgeInsets.all(16),
                      child: Text('Handover completed! Customer review prompt sent via WhatsApp.'),
                    ),
                  ),
              ],
            ),
    );
  }

  Widget _buildCollectionForm(String sessionId) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Vehicle Collection & Inspection', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 12),
            TextField(
              controller: _fuelCtrl,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Fuel Level (%)', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 8),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Existing Visible Damage'),
              value: _damageFlag,
              onChanged: (v) => setState(() => _damageFlag = v),
            ),
            if (_damageFlag)
              TextField(
                controller: _damageNotesCtrl,
                decoration: const InputDecoration(labelText: 'Damage Notes', border: OutlineInputBorder()),
              ),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: _submitting
                  ? null
                  : () => _runAction(() async {
                        await widget.api.collectVehicle(
                          sessionId,
                          fuelLevelPct: int.tryParse(_fuelCtrl.text),
                          existingDamageFlag: _damageFlag,
                          damageNotes: _damageNotesCtrl.text.isEmpty ? null : _damageNotesCtrl.text,
                        );
                        _showMsg('Vehicle collected & remote slot allocated!');
                      }),
              child: const Text('Collect & Allocate Parking Slot'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildRetrievalControls(String sessionId, String status) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (status == 'RETRIEVAL_REQUESTED' || status == 'RETRIEVAL_ASSIGNED')
          FilledButton(
            onPressed: _submitting
                ? null
                : () => _runAction(() => widget.api.advanceRetrievalProgress(sessionId, 'RETRIEVING')),
            child: const Text('Start Retrieval (Walking to Facility)'),
          ),
        const SizedBox(height: 10),
        if (status == 'RETRIEVING')
          OutlinedButton(
            onPressed: _submitting
                ? null
                : () => _runAction(() => widget.api.advanceRetrievalProgress(sessionId, 'ON_THE_WAY')),
            child: const Text('Notify: Vehicle On The Way'),
          ),
        const SizedBox(height: 10),
        if (status == 'RETRIEVING' || status == 'RETRIEVAL_ASSIGNED')
          FilledButton(
            onPressed: _submitting
                ? null
                : () => _runAction(() => widget.api.advanceRetrievalProgress(sessionId, 'READY_FOR_PICKUP')),
            child: const Text('Mark Ready for Pickup (Send OTP)'),
          ),
      ],
    );
  }

  Widget _buildOtpHandover(String sessionId) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Secure OTP Handover', style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            const Text(
              'Enter the 6-digit handover code shown on the guest’s ValetIQ pass:',
              style: TextStyle(color: Colors.white70),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _otpCtrl,
              keyboardType: TextInputType.number,
              maxLength: 6,
              decoration: const InputDecoration(labelText: 'Customer Handover Code', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 10),
            FilledButton(
              onPressed: _submitting
                  ? null
                  : () => _runAction(() async {
                        await widget.api.verifyHandoverOtp(sessionId, _otpCtrl.text.trim());
                        _showMsg('Handover verified & slot released!');
                      }),
              child: const Text('Verify Code & Complete Handover'),
            ),
            const SizedBox(height: 8),
            OutlinedButton(
              onPressed: _submitting
                  ? null
                  : () => _runAction(() async {
                        await widget.api.regenerateHandoverCode(sessionId);
                        _showMsg('New handover code issued for guest pass.');
                      }),
              child: const Text('Regenerate Handover Code'),
            ),
          ],
        ),
      ),
    );
  }
}
