import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../core/media/media_capture_service.dart';
import '../../design_system/crew_components.dart';
import '../../design_system/valet_theme.dart';
import '../../models/crew_models.dart';
import '../../services/api_client.dart';

class CrewTaskDetailScreen extends StatefulWidget {
  const CrewTaskDetailScreen({
    super.key,
    required this.api,
    required this.mediaService,
    required this.assignment,
    required this.wsConnected,
  });

  final ValetApiClient api;
  final CrewMediaCaptureService mediaService;
  final CrewAssignment assignment;
  final bool wsConnected;

  @override
  State<CrewTaskDetailScreen> createState() => _CrewTaskDetailScreenState();
}

class _CrewTaskDetailScreenState extends State<CrewTaskDetailScreen> {
  CrewSession? _session;
  String _assignmentStatus = '';
  bool _loading = true;
  bool _submitting = false;
  String? _error;

  // Inspection draft state (preserved across recoverable failures)
  String _fuelPreset = '75%';
  final _customFuelCtrl = TextEditingController(text: '75');
  final _damageNotesCtrl = TextEditingController();
  bool _damageFlag = false;

  // Photo upload tracking
  CapturedInspectionPhoto? _localPhoto;
  String? _uploadedPhotoUrl;
  bool _uploadingPhoto = false;
  String? _photoUploadError;

  // Authorized private photos fetched with Bearer token
  final Map<String, Uint8List> _privatePhotos = {};
  String? _privatePhotoError;

  // Handover OTP entry
  final _otpCtrl = TextEditingController();
  String? _otpError;

  @override
  void initState() {
    super.initState();
    _assignmentStatus = widget.assignment.assignmentStatus;
    _loadSession();
  }

  @override
  void dispose() {
    _customFuelCtrl.dispose();
    _damageNotesCtrl.dispose();
    _otpCtrl.dispose();
    _privatePhotos.clear();
    super.dispose();
  }

  Future<void> _loadSession() async {
    try {
      final raw = await widget.api.getSession(widget.assignment.sessionId);
      if (!mounted) return;
      final sess = CrewSession.fromJson(raw);
      setState(() {
        _session = sess;
        _error = null;
        _loading = false;
      });
      await _loadPrivatePhotos(sess.inspectionPhotoUrls);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _loadPrivatePhotos(List<String> urls) async {
    for (final url in urls) {
      if (_privatePhotos.containsKey(url)) continue;
      try {
        final bytes = await widget.api.fetchPrivatePhotoBytes(url);
        if (!mounted) return;
        setState(() {
          _privatePhotos[url] = bytes;
          _privatePhotoError = null;
        });
      } catch (e) {
        if (!mounted) return;
        setState(() => _privatePhotoError = e.toString().replaceFirst('Exception: ', ''));
      }
    }
  }

  Future<void> _captureAndUpload({required bool fromCamera}) async {
    setState(() {
      _photoUploadError = null;
      _uploadingPhoto = true;
    });
    try {
      final picked = fromCamera
          ? await widget.mediaService.captureFromCamera()
          : await widget.mediaService.pickFromGallery();
      if (picked == null) {
        if (mounted) setState(() => _uploadingPhoto = false);
        return;
      }
      setState(() => _localPhoto = picked);
      final res = await widget.api.uploadPhotoBytes(
        widget.assignment.sessionId,
        picked.bytes,
        filename: picked.filename,
      );
      if (!mounted) return;
      setState(() {
        _uploadedPhotoUrl = res['photo_url'] as String?;
        _uploadingPhoto = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _uploadingPhoto = false;
        _photoUploadError = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _retryUpload() async {
    final photo = _localPhoto;
    if (photo == null) return;
    setState(() {
      _photoUploadError = null;
      _uploadingPhoto = true;
    });
    try {
      final res = await widget.api.uploadPhotoBytes(
        widget.assignment.sessionId,
        photo.bytes,
        filename: photo.filename,
      );
      if (!mounted) return;
      setState(() {
        _uploadedPhotoUrl = res['photo_url'] as String?;
        _uploadingPhoto = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _uploadingPhoto = false;
        _photoUploadError = e.toString().replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _runAction(Future<void> Function() fn) async {
    if (_submitting) return;
    setState(() {
      _submitting = true;
      _error = null;
    });
    try {
      await fn();
      await _loadSession();
    } catch (e) {
      if (mounted) {
        setState(() => _error = e.toString().replaceFirst('Exception: ', ''));
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  String _phaseTitle(CrewTaskPhase phase) {
    return switch (phase) {
      CrewTaskPhase.collectionRespond => 'Collection request',
      CrewTaskPhase.collectionInspection => 'Vehicle inspection',
      CrewTaskPhase.parkingConfirm => 'Parking assignment',
      CrewTaskPhase.parked => 'Vehicle parked',
      CrewTaskPhase.retrievalRespond => 'Retrieval request',
      CrewTaskPhase.retrievalStart || CrewTaskPhase.retrievalMarkReady => 'Vehicle retrieval',
      CrewTaskPhase.readyForPickup => 'Secure handover',
      CrewTaskPhase.completed => 'Task completed',
      CrewTaskPhase.cancelled => 'Task cancelled',
      CrewTaskPhase.unknown => 'Task details',
    };
  }

  Widget? _buildGuidanceWidget(CrewTaskPhase phase, CrewSession sess) {
    final loc = sess.parkingLocation;
    if (phase == CrewTaskPhase.completed || phase == CrewTaskPhase.cancelled) {
      return null;
    }
    if (phase == CrewTaskPhase.readyForPickup) {
      return const Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('PICKUP DESTINATION', style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800)),
          SizedBox(height: 2),
          Text('Main Pickup Desk · Verify guest handover code', style: ValetTypography.guidance),
        ],
      );
    }
    if (phase == CrewTaskPhase.retrievalRespond ||
        phase == CrewTaskPhase.retrievalStart ||
        phase == CrewTaskPhase.retrievalMarkReady) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            loc != null ? 'From: ${loc.bayDisplay} (${loc.hierarchyLine})' : 'From: Assigned parking bay',
            style: ValetTypography.guidance,
          ),
          const SizedBox(height: 4),
          const Text('To: Main Pickup Desk', style: ValetTypography.guidance),
        ],
      );
    }
    if (phase == CrewTaskPhase.parkingConfirm && loc != null) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(loc.bayDisplay, style: ValetTypography.bayNumber),
          const SizedBox(height: 2),
          Text(loc.hierarchyLine, style: ValetTypography.guidance),
        ],
      );
    }
    return const Text(
      'Meet guest at Main Entrance Arrival Lane to inspect and collect keys.',
      style: ValetTypography.guidance,
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final sess = _session;
    final phase = sess == null
        ? CrewTaskPhase.unknown
        : mapCrewTaskPhase(
            sessionStatus: sess.sessionStatus,
            assignmentType: widget.assignment.assignmentType,
            assignmentStatus: _assignmentStatus,
          );

    return Scaffold(
      appBar: AppBar(
        title: Text(_phaseTitle(phase), style: const TextStyle(fontWeight: FontWeight.w800)),
        actions: [
          IconButton(onPressed: _loadSession, icon: const Icon(Icons.refresh), tooltip: 'Refresh'),
        ],
      ),
      body: SafeArea(
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
                padding: const EdgeInsets.all(16),
                children: [
                  if (_error != null)
                    Container(
                      padding: const EdgeInsets.all(12),
                      margin: const EdgeInsets.only(bottom: 12),
                      decoration: BoxDecoration(
                        color: ValetPalette.danger.withValues(alpha: 0.16),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: ValetPalette.danger.withValues(alpha: 0.5)),
                      ),
                      child: Text(
                        _error!,
                        style: TextStyle(
                          color: isDark ? ValetPalette.dangerTextNight : ValetPalette.dangerTextDay,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  if (sess != null) ...[
                    TaskSummaryCard(
                      priorityLabel:
                          '${formatAssignmentTypeLabel(widget.assignment.assignmentType)} · ${formatSessionStatusLabel(sess.sessionStatus)}',
                      registrationNumber: (sess.registrationNumber?.isNotEmpty ?? false)
                          ? sess.registrationNumber!
                          : 'Plate unavailable',
                      vehicleModel: [
                        sess.vehicleModel ?? 'Vehicle details pending',
                        if (sess.vehicleColor != null && sess.vehicleColor!.isNotEmpty) sess.vehicleColor!,
                      ].join(' · '),
                      ticketCode: sess.ticketCode.isNotEmpty ? sess.ticketCode : widget.assignment.ticketCode,
                      guidanceWidget: _buildGuidanceWidget(phase, sess),
                    ),
                    const SizedBox(height: 14),
                  ],
                if (phase == CrewTaskPhase.collectionRespond || phase == CrewTaskPhase.retrievalRespond)
                  _buildAcceptSection(),
                if (phase == CrewTaskPhase.collectionInspection && sess != null)
                  _buildInspectionForm(sess.sessionId),
                if (phase == CrewTaskPhase.parkingConfirm && sess != null)
                  _buildParkingConfirm(sess),
                if (phase == CrewTaskPhase.retrievalStart && sess != null)
                  PrimaryTaskButton(
                    label: 'Start Retrieval',
                    isLoading: _submitting,
                    onPressed: () => _runAction(
                      () => widget.api.advanceRetrievalProgress(sess.sessionId, 'RETRIEVING'),
                    ),
                  ),
                if (phase == CrewTaskPhase.retrievalMarkReady && sess != null) ...[
                  OutlinedButton(
                    onPressed: _submitting
                        ? null
                        : () => _runAction(
                              () => widget.api.advanceRetrievalProgress(sess.sessionId, 'ON_THE_WAY'),
                            ),
                    child: const Text('Notify: Vehicle On The Way'),
                  ),
                  const SizedBox(height: 10),
                  PrimaryTaskButton(
                    label: 'Mark Ready for Pickup',
                    isLoading: _submitting,
                    onPressed: () => _runAction(
                      () => widget.api.advanceRetrievalProgress(sess.sessionId, 'READY_FOR_PICKUP'),
                    ),
                  ),
                ],
                if (phase == CrewTaskPhase.readyForPickup && sess != null) _buildOtpHandover(sess.sessionId),
                if (phase == CrewTaskPhase.completed || phase == CrewTaskPhase.cancelled)
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(18),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.stretch,
                        children: [
                          Text(
                            phase == CrewTaskPhase.completed ? 'Task Completed' : 'Session Cancelled',
                            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                          ),
                          const SizedBox(height: 10),
                          PrimaryTaskButton(
                            label: 'Return to Next Task',
                            onPressed: () => Navigator.of(context).pop(),
                          ),
                        ],
                      ),
                    ),
                  ),
                if (sess != null && sess.inspectionPhotoUrls.isNotEmpty) ...[
                  const SizedBox(height: 16),
                  _buildPrivateMediaSection(sess.inspectionPhotoUrls),
                ],
              ],
            ),
      ),
    );
  }

  Widget _buildAcceptSection() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        PrimaryTaskButton(
          label: 'Accept Assignment',
          isLoading: _submitting,
          onPressed: () => _runAction(() async {
            await widget.api.respondAssignment(widget.assignment.assignmentId, accept: true);
            setState(() => _assignmentStatus = 'ACCEPTED');
          }),
        ),
        const SizedBox(height: 10),
        OutlinedButton(
          onPressed: _submitting
              ? null
              : () async {
                  final ok = await CrewConfirmDialog.show(
                    context,
                    title: 'Decline Task?',
                    message: 'This task will be reassigned to another available valet.',
                    confirmLabel: 'Decline',
                  );
                  if (!ok) return;
                  await _runAction(() async {
                    await widget.api.respondAssignment(
                      widget.assignment.assignmentId,
                      accept: false,
                      reason: 'Valet unavailable',
                    );
                    if (mounted) Navigator.of(context).pop();
                  });
                },
          child: const Text('Decline Assignment'),
        ),
      ],
    );
  }

  Widget _buildInspectionForm(String sessionId) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final hasFailedPendingPhoto = _localPhoto != null && _uploadedPhotoUrl == null;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Vehicle Inspection & Receipt', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
            const SizedBox(height: 12),
            const Text('Fuel Level', style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            InspectionPresetChips(
              options: const ['Empty', '25%', '50%', '75%', '100%', 'Custom'],
              selected: _fuelPreset,
              onSelected: (val) {
                setState(() {
                  _fuelPreset = val;
                  if (val == 'Empty') {
                    _customFuelCtrl.text = '0';
                  } else if (val != 'Custom') {
                    _customFuelCtrl.text = val.replaceAll('%', '');
                  }
                });
              },
            ),
            if (_fuelPreset == 'Custom') ...[
              const SizedBox(height: 12),
              TextField(
                controller: _customFuelCtrl,
                keyboardType: TextInputType.number,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                decoration: const InputDecoration(
                  labelText: 'Custom Fuel Level (%)',
                  hintText: '0 - 100',
                  border: OutlineInputBorder(),
                ),
              ),
            ],
            const SizedBox(height: 10),
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text('Existing Visible Damage', style: TextStyle(fontWeight: FontWeight.w600)),
              value: _damageFlag,
              onChanged: (v) => setState(() => _damageFlag = v),
            ),
            if (_damageFlag) ...[
              const SizedBox(height: 6),
              TextField(
                controller: _damageNotesCtrl,
                decoration: const InputDecoration(labelText: 'Damage Notes', border: OutlineInputBorder()),
              ),
            ],
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _uploadingPhoto ? null : () => _captureAndUpload(fromCamera: true),
                    icon: const Icon(Icons.camera_alt_outlined),
                    label: const Text('Capture Photo'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _uploadingPhoto ? null : () => _captureAndUpload(fromCamera: false),
                    icon: const Icon(Icons.photo_library_outlined),
                    label: const Text('Gallery'),
                  ),
                ),
              ],
            ),
            if (_localPhoto != null) ...[
              const SizedBox(height: 10),
              ClipRRect(
                borderRadius: BorderRadius.circular(10),
                child: Image.memory(_localPhoto!.bytes, height: 110, fit: BoxFit.cover),
              ),
              const SizedBox(height: 8),
              if (_uploadingPhoto) const LinearProgressIndicator(),
              if (_uploadedPhotoUrl != null)
                Text(
                  'Inspection photo uploaded cleanly.',
                  style: TextStyle(
                    color: isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              if (_photoUploadError != null)
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Text(
                        _photoUploadError!,
                        style: TextStyle(
                          color: isDark ? ValetPalette.dangerTextNight : ValetPalette.dangerTextDay,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    TextButton(onPressed: _retryUpload, child: const Text('Retry Upload')),
                  ],
                ),
            ],
            const SizedBox(height: 16),
            PrimaryTaskButton(
              label: 'Confirm Receipt & Allocate Bay',
              isLoading: _submitting,
              onPressed: (hasFailedPendingPhoto || _uploadingPhoto || _submitting)
                  ? null
                  : () async {
                      final parsedFuel = int.tryParse(_customFuelCtrl.text);
                      if (parsedFuel == null || parsedFuel < 0 || parsedFuel > 100) {
                        setState(() => _error = 'Enter a fuel level between 0 and 100%.');
                        return;
                      }
                      final ok = await CrewConfirmDialog.show(
                        context,
                        title: 'Confirm Vehicle Receipt?',
                        message: 'Confirm physical keys and inspection details are accurate before parking.',
                        confirmLabel: 'Confirm Receipt',
                      );
                      if (!ok) return;
                      await _runAction(() async {
                        await widget.api.collectVehicle(
                          sessionId,
                          fuelLevelPct: parsedFuel,
                          existingDamageFlag: _damageFlag,
                          damageNotes: _damageNotesCtrl.text.isEmpty ? null : _damageNotesCtrl.text,
                          photoUrls: _uploadedPhotoUrl != null ? [_uploadedPhotoUrl!] : const [],
                        );
                      });
                    },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildParkingConfirm(CrewSession sess) {
    final loc = sess.parkingLocation;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Assigned Parking Bay', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
            const SizedBox(height: 8),
            if (loc != null) ...[
              Text(loc.bayDisplay, style: ValetTypography.bayNumber),
              const SizedBox(height: 4),
              Text(loc.hierarchyLine, style: ValetTypography.guidance),
            ] else
              const Text('Follow facility supervisor guidance', style: ValetTypography.guidance),
            const SizedBox(height: 16),
            PrimaryTaskButton(
              label: 'Confirm Vehicle Parked',
              isLoading: _submitting,
              onPressed: _submitting
                  ? null
                  : () async {
                      final ok = await CrewConfirmDialog.show(
                        context,
                        title: 'Confirm Vehicle Parked?',
                        message:
                            'Confirm the vehicle is locked and parked in ${loc?.formattedBay ?? 'the assigned bay'}.',
                        confirmLabel: 'Confirm Parked',
                      );
                      if (!ok) return;
                      await _runAction(() => widget.api.confirmParked(sess.sessionId));
                    },
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildOtpHandover(String sessionId) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    Future<void> submitOtp() async {
      if (_submitting) return;
      final code = _otpCtrl.text.trim();
      if (code.length != 6) {
        setState(() => _otpError = 'Enter the complete 6-digit handover code.');
        return;
      }
      setState(() => _otpError = null);
      try {
        await _runAction(() => widget.api.verifyHandoverOtp(sessionId, code));
      } catch (e) {
        if (mounted) setState(() => _otpError = e.toString().replaceFirst('Exception: ', ''));
      }
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('Secure Handover Verification', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800)),
            const SizedBox(height: 6),
            const Text('Enter the 6-digit code shown on the guest’s ValetIQ pass.'),
            if (_otpError != null) ...[
              const SizedBox(height: 8),
              Text(
                _otpError!,
                style: TextStyle(
                  color: isDark ? ValetPalette.dangerTextNight : ValetPalette.dangerTextDay,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
            const SizedBox(height: 12),
            TextField(
              controller: _otpCtrl,
              keyboardType: TextInputType.number,
              textInputAction: TextInputAction.done,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              maxLength: 6,
              onSubmitted: (_) => submitOtp(),
              decoration: const InputDecoration(
                labelText: 'Customer Handover Code',
                hintText: '6-digit code',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 10),
            PrimaryTaskButton(
              label: 'Verify Code & Complete Handover',
              isLoading: _submitting,
              onPressed: _submitting ? null : submitOtp,
            ),
            const SizedBox(height: 10),
            OutlinedButton(
              onPressed: _submitting
                  ? null
                  : () => _runAction(() => widget.api.regenerateHandoverCode(sessionId)),
              child: const Text('Regenerate Handover Code'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildPrivateMediaSection(List<String> urls) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Inspection Photos (${urls.length})', style: const TextStyle(fontWeight: FontWeight.w800)),
            const SizedBox(height: 10),
            if (_privatePhotoError != null) Text(_privatePhotoError!, style: const TextStyle(color: Colors.redAccent)),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: urls.map((u) {
                final bytes = _privatePhotos[u];
                if (bytes == null) {
                  return const SizedBox(
                    width: 88,
                    height: 88,
                    child: Center(child: CircularProgressIndicator(strokeWidth: 2)),
                  );
                }
                return ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Image.memory(bytes, width: 88, height: 88, fit: BoxFit.cover),
                );
              }).toList(),
            ),
          ],
        ),
      ),
    );
  }
}
