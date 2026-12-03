import 'package:flutter/material.dart';
import 'valet_theme.dart';

/// Geometric ValetIQ trajectory brand mark matching Command & Guest.
class ValetBrandMark extends StatelessWidget {
  const ValetBrandMark({super.key, this.size = 30});

  final double size;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bg = isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary;
    final fg = isDark ? ValetPalette.nightOnPrimary : ValetPalette.dayOnPrimary;
    return Semantics(
      excludeSemantics: true,
      child: SizedBox(
        width: size,
        height: size,
        child: CustomPaint(
          painter: _ValetBrandMarkPainter(bg: bg, fg: fg),
        ),
      ),
    );
  }
}

class _ValetBrandMarkPainter extends CustomPainter {
  _ValetBrandMarkPainter({required this.bg, required this.fg});

  final Color bg;
  final Color fg;

  @override
  void paint(Canvas canvas, Size size) {
    final sx = size.width / 28.0;
    final sy = size.height / 28.0;
    canvas.save();
    canvas.scale(sx, sy);

    final bgPaint = Paint()..color = bg;
    canvas.drawRRect(
      RRect.fromRectAndRadius(const Rect.fromLTWH(0, 0, 28, 28), const Radius.circular(7)),
      bgPaint,
    );

    final vPaint = Paint()
      ..color = fg
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.4
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    final vPath = Path()
      ..moveTo(7.5, 8.5)
      ..lineTo(14, 19.5)
      ..lineTo(20.5, 8.5);
    canvas.drawPath(vPath, vPaint);

    final lanePaint = Paint()
      ..color = fg.withValues(alpha: 0.65)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.0
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(14, 6.5), const Offset(14, 13), lanePaint);

    canvas.drawCircle(const Offset(14, 19.5), 2.0, Paint()..color = fg);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _ValetBrandMarkPainter oldDelegate) =>
      oldDelegate.bg != bg || oldDelegate.fg != fg;
}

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
        onPressed: (isLoading || onPressed == null) ? null : onPressed,
        style: ElevatedButton.styleFrom(
          backgroundColor: bg,
          foregroundColor: fg,
          disabledBackgroundColor: bg.withValues(alpha: 0.38),
          disabledForegroundColor: fg.withValues(alpha: 0.7),
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
        ),
        child: isLoading
            ? SizedBox(
                width: 22,
                height: 22,
                child: CircularProgressIndicator(strokeWidth: 2.5, color: fg),
              )
            : Text(label, textAlign: TextAlign.center),
      ),
    );
  }
}

class VehiclePlateBadge extends StatelessWidget {
  const VehiclePlateBadge({super.key, required this.registrationNumber});

  final String registrationNumber;

  @override
  Widget build(BuildContext context) {
    return Text(
      registrationNumber,
      style: ValetTypography.plate,
      maxLines: 2,
      overflow: TextOverflow.ellipsis,
    );
  }
}

class TaskSummaryCard extends StatelessWidget {
  const TaskSummaryCard({
    super.key,
    required this.priorityLabel,
    required this.registrationNumber,
    required this.vehicleModel,
    this.ticketCode,
    this.guidance,
    this.guidanceWidget,
  });

  final String priorityLabel;
  final String registrationNumber;
  final String vehicleModel;
  final String? ticketCode;
  final String? guidance;
  final Widget? guidanceWidget;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final prioColor = isDark ? ValetPalette.nightPriority : ValetPalette.dayPriority;
    final muted = isDark ? ValetPalette.nightMuted : ValetPalette.dayMuted;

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
            Text(vehicleModel, style: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600)),
            if (ticketCode != null && ticketCode!.isNotEmpty) ...[
              const SizedBox(height: 6),
              SelectableText(
                'Ticket: $ticketCode',
                style: TextStyle(
                  fontSize: 12.5,
                  fontWeight: FontWeight.w600,
                  color: muted,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
            if (guidanceWidget != null || (guidance != null && guidance!.isNotEmpty)) ...[
              const SizedBox(height: 12),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: isDark ? ValetPalette.nightSurfaceElevated : ValetPalette.daySurfaceElevated,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: isDark ? ValetPalette.nightBorder : ValetPalette.dayBorder,
                  ),
                ),
                child: guidanceWidget ?? Text(guidance!, style: ValetTypography.guidance),
              ),
            ],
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
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final bg = online
        ? (isDark ? ValetPalette.nightPrimary.withValues(alpha: 0.18) : const Color(0xFFDCFCE7))
        : (isDark ? ValetPalette.danger.withValues(alpha: 0.24) : const Color(0xFFFEE2E2));
    final fg = online
        ? (isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary)
        : (isDark ? ValetPalette.dangerTextNight : ValetPalette.dangerTextDay);

    return Semantics(
      label: online ? 'Network online' : 'Network offline',
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          online ? 'Online' : 'Offline',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.w800,
            color: fg,
          ),
        ),
      ),
    );
  }
}

enum GpsTrackingDisplayState {
  permissionNeeded,
  paused,
  dispatchStandby,
  activeTransit,
}

class GpsPermissionBadge extends StatelessWidget {
  const GpsPermissionBadge({
    super.key,
    required this.state,
  });

  final GpsTrackingDisplayState state;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final (label, color) = switch (state) {
      GpsTrackingDisplayState.permissionNeeded => (
          'GPS: Permission needed',
          isDark ? ValetPalette.warningTextNight : ValetPalette.warningTextDay,
        ),
      GpsTrackingDisplayState.paused => (
          'GPS: Ready (paused)',
          isDark ? ValetPalette.nightMuted : ValetPalette.dayMuted,
        ),
      GpsTrackingDisplayState.dispatchStandby => (
          'GPS: Dispatch standby',
          isDark ? ValetPalette.nightPriority : ValetPalette.dayPriority,
        ),
      GpsTrackingDisplayState.activeTransit => (
          'GPS: Active transit',
          isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary,
        ),
    };
    return Text(
      label,
      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: color),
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
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final (label, color) = switch (state) {
      CrewSyncState.synced => (
          'Synced',
          isDark ? ValetPalette.nightPrimary : ValetPalette.dayPrimary,
        ),
      CrewSyncState.pending => (
          '$pendingCount pending',
          isDark ? ValetPalette.warningTextNight : ValetPalette.warningTextDay,
        ),
      CrewSyncState.failed => (
          'Sync failed',
          isDark ? ValetPalette.dangerTextNight : ValetPalette.dangerTextDay,
        ),
    };
    return Text(label, style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: color));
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
    this.labelBuilder,
    this.enabled = true,
  });

  final List<String> options;
  final String selected;
  final ValueChanged<String> onSelected;
  final String Function(String)? labelBuilder;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: 8,
      runSpacing: 8,
      children: options.map((opt) {
        final isSel = opt == selected;
        final text = labelBuilder != null ? labelBuilder!(opt) : opt;
        return ChoiceChip(
          label: Text(text),
          selected: isSel,
          onSelected: enabled ? (_) => onSelected(opt) : null,
        );
      }).toList(),
    );
  }
}
