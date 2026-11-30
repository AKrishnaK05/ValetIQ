import 'package:flutter/material.dart';
import 'valet_theme.dart';

/// High-contrast >=56dp primary field action button.
class PrimaryTaskButton extends StatelessWidget {
  const PrimaryTaskButton({
    super.key,
    required this.label,
    required this.onPressed,
    this.isWarning = false,
    this.isLoading = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool isWarning;
  final bool isLoading;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bg = isWarning
        ? ValetPalette.warning
        : (isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary);
    final fg = isWarning
        ? const Color(0xFF1C1917)
        : (isDark ? ValetPalette.nightOnPrimary : ValetPalette.dayOnPrimary);

    return SizedBox(
      width: double.infinity,
      height: 58,
      child: ElevatedButton(
        onPressed: isLoading ? null : onPressed,
        style: ElevatedButton.styleFrom(
          backgroundColor: bg,
          foregroundColor: fg,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
        ),
        child: isLoading
            ? SizedBox(
                width: 22,
                height: 22,
                child: CircularProgressIndicator(strokeWidth: 2.5, color: fg),
              )
            : Text(label),
      ),
    );
  }
}

class VehiclePlateBadge extends StatelessWidget {
  const VehiclePlateBadge({super.key, required this.registrationNumber});

  final String registrationNumber;

  @override
  Widget build(BuildContext context) {
    return Text(registrationNumber, style: ValetTypography.plate);
  }
}

class TaskSummaryCard extends StatelessWidget {
  const TaskSummaryCard({
    super.key,
    required this.priorityLabel,
    required this.registrationNumber,
    required this.vehicleModel,
    required this.guidance,
  });

  final String priorityLabel;
  final String registrationNumber;
  final String vehicleModel;
  final String guidance;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final prioColor = isDark ? ValetPalette.nightPriority : ValetPalette.dayPriority;

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(priorityLabel, style: ValetTypography.priorityLabel.copyWith(color: prioColor)),
            const SizedBox(height: 6),
            VehiclePlateBadge(registrationNumber: registrationNumber),
            const SizedBox(height: 4),
            Text(vehicleModel, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: isDark ? Colors.white10 : Colors.black.withValues(alpha: 0.06),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(guidance, style: ValetTypography.guidance),
            ),
          ],
        ),
      ),
    );
  }
}

class ConnectivityBadge extends StatelessWidget {
  const ConnectivityBadge({super.key, required this.online});
  final bool online;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      label: online ? 'Network online' : 'Network offline',
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: online ? Colors.green.withValues(alpha: 0.18) : Colors.red.withValues(alpha: 0.2),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          online ? 'ONLINE' : 'OFFLINE',
          style: TextStyle(
            fontSize: 11.5,
            fontWeight: FontWeight.w800,
            color: online ? Colors.greenAccent.shade400 : Colors.redAccent.shade200,
          ),
        ),
      ),
    );
  }
}

class GpsPermissionBadge extends StatelessWidget {
  const GpsPermissionBadge({super.key, required this.granted, required this.trackingActive});
  final bool granted;
  final bool trackingActive;

  @override
  Widget build(BuildContext context) {
    final label = !granted
        ? 'GPS: PERMISSION NOT GRANTED'
        : (trackingActive ? 'GPS: ACTIVE TRANSIT' : 'GPS: READY (PAUSED)');
    return Text(
      label,
      style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700),
    );
  }
}

enum CrewSyncState { synced, pending, failed }

class SyncStatusBadge extends StatelessWidget {
  const SyncStatusBadge({super.key, required this.state, this.pendingCount = 0});
  final CrewSyncState state;
  final int pendingCount;

  @override
  Widget build(BuildContext context) {
    final label = switch (state) {
      CrewSyncState.synced => 'SYNCED',
      CrewSyncState.pending => '$pendingCount PENDING',
      CrewSyncState.failed => 'SYNC FAILED',
    };
    return Text(label, style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700));
  }
}

class CrewConfirmDialog {
  static Future<bool> show(
    BuildContext context, {
    required String title,
    required String message,
    String confirmLabel = 'Confirm',
  }) async {
    final res = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Text(message),
        actions: [
          TextButton(onPressed: () => Navigator.of(ctx).pop(false), child: const Text('Cancel')),
          ElevatedButton(onPressed: () => Navigator.of(ctx).pop(true), child: Text(confirmLabel)),
        ],
      ),
    );
    return res ?? false;
  }
}

class InspectionPresetChips extends StatelessWidget {
  const InspectionPresetChips({
    super.key,
    required this.options,
    required this.selected,
    required this.onSelected,
  });

  final List<String> options;
  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: options.map((opt) {
        final isSel = opt == selected;
        return ChoiceChip(
          label: Text(opt, style: const TextStyle(fontWeight: FontWeight.w700)),
          selected: isSel,
          onSelected: (_) => onSelected(opt),
        );
      }).toList(),
    );
  }
}
