enum CrewTaskPhase {
  collectionRespond,
  collectionInspection,
  parkingConfirm,
  parked,
  retrievalRespond,
  retrievalStart,
  retrievalMarkReady,
  readyForPickup,
  completed,
  cancelled,
  unknown,
}

String formatAvailabilityLabel(String status) {
  return switch (status) {
    'AVAILABLE' => 'Available',
    'ON_BREAK' => 'On break',
    'OFF_DUTY' => 'Off duty',
    'BUSY_COLLECTION' => 'Busy · Collection',
    'BUSY_RETRIEVAL' => 'Busy · Retrieval',
    _ => _humanizeEnum(status),
  };
}

String formatAssignmentTypeLabel(String type) {
  return switch (type) {
    'COLLECTION' => 'Collection',
    'RETRIEVAL' => 'Retrieval',
    _ => _humanizeEnum(type),
  };
}

String formatAssignmentStatusLabel(String status) {
  return switch (status) {
    'ASSIGNED' => 'Assigned',
    'ACCEPTED' => 'Accepted',
    'IN_PROGRESS' => 'In progress',
    'COMPLETED' => 'Completed',
    'DECLINED' => 'Declined',
    _ => _humanizeEnum(status),
  };
}

String formatSessionStatusLabel(String status) {
  return switch (status) {
    'REQUESTED' => 'Requested',
    'COLLECTION_ASSIGNED' => 'Collection assigned',
    'RECEIVED' => 'Received',
    'PARKING_ASSIGNED' => 'Parking assigned',
    'PARKED' => 'Parked',
    'RETRIEVAL_REQUESTED' => 'Retrieval requested',
    'RETRIEVAL_ASSIGNED' => 'Retrieval assigned',
    'RETRIEVING' => 'Retrieving',
    'READY_FOR_PICKUP' => 'Ready for pickup',
    'COMPLETED' => 'Completed',
    'CANCELLED' => 'Cancelled',
    _ => _humanizeEnum(status),
  };
}

String _humanizeEnum(String raw) {
  if (raw.isEmpty) return raw;
  final words = raw.toLowerCase().split('_').where((w) => w.isNotEmpty).toList();
  if (words.isEmpty) return raw;
  final first = words.first[0].toUpperCase() + words.first.substring(1);
  return [first, ...words.skip(1)].join(' ');
}

class CrewAssignment {
  CrewAssignment({
    required this.assignmentId,
    required this.sessionId,
    required this.ticketCode,
    required this.assignmentType,
    required this.assignmentStatus,
    this.sessionStatus,
    this.registrationNumber,
    this.vehicleModel,
    this.vehicleColor,
    this.parkingLocation,
  });

  final String assignmentId;
  final String sessionId;
  final String ticketCode;
  final String assignmentType;
  final String assignmentStatus;
  final String? sessionStatus;
  final String? registrationNumber;
  final String? vehicleModel;
  final String? vehicleColor;
  final CrewParkingLocation? parkingLocation;

  bool get isActiveTrip => assignmentStatus == 'ACCEPTED' || assignmentStatus == 'IN_PROGRESS';

  CrewAssignment copyWithSession(CrewSession session) {
    return CrewAssignment(
      assignmentId: assignmentId,
      sessionId: sessionId,
      ticketCode: session.ticketCode.isNotEmpty ? session.ticketCode : ticketCode,
      assignmentType: assignmentType,
      assignmentStatus: assignmentStatus,
      sessionStatus: session.sessionStatus.isNotEmpty ? session.sessionStatus : sessionStatus,
      registrationNumber: session.registrationNumber ?? registrationNumber,
      vehicleModel: session.vehicleModel ?? vehicleModel,
      vehicleColor: session.vehicleColor ?? vehicleColor,
      parkingLocation: session.parkingLocation ?? parkingLocation,
    );
  }

  CrewAssignment copyWithStatus(String nextAssignmentStatus) {
    return CrewAssignment(
      assignmentId: assignmentId,
      sessionId: sessionId,
      ticketCode: ticketCode,
      assignmentType: assignmentType,
      assignmentStatus: nextAssignmentStatus,
      sessionStatus: sessionStatus,
      registrationNumber: registrationNumber,
      vehicleModel: vehicleModel,
      vehicleColor: vehicleColor,
      parkingLocation: parkingLocation,
    );
  }

  factory CrewAssignment.fromJson(Map<String, dynamic> json) {
    final loc = json['parking_location'];
    return CrewAssignment(
      assignmentId: json['assignment_id'] as String,
      sessionId: json['session_id'] as String,
      ticketCode: (json['ticket_code'] as String?) ?? 'TICKET',
      assignmentType: (json['assignment_type'] as String?) ?? 'COLLECTION',
      assignmentStatus: (json['assignment_status'] as String?) ?? 'ASSIGNED',
      sessionStatus: json['session_status'] as String?,
      registrationNumber: json['registration_number'] as String?,
      vehicleModel: json['vehicle_model'] as String?,
      vehicleColor: json['vehicle_color'] as String?,
      parkingLocation: loc is Map<String, dynamic> ? CrewParkingLocation.fromJson(loc) : null,
    );
  }
}

class CrewParkingLocation {
  CrewParkingLocation({
    required this.facilityName,
    this.zone,
    this.row,
    this.slotNumber,
  });

  final String facilityName;
  final String? zone;
  final String? row;
  final String? slotNumber;

  String get bayDisplay {
    if (slotNumber != null && slotNumber!.isNotEmpty) {
      return 'Bay $slotNumber';
    }
    return 'Assigned bay';
  }

  String get hierarchyLine {
    final parts = [
      facilityName,
      if (zone != null && zone!.isNotEmpty) zone!,
      if (row != null && row!.isNotEmpty) row!,
    ];
    return parts.join(' · ');
  }

  String get formattedBay {
    final parts = [
      if (zone != null && zone!.isNotEmpty) zone!,
      if (row != null && row!.isNotEmpty) row!,
      if (slotNumber != null && slotNumber!.isNotEmpty) 'Bay $slotNumber',
    ];
    return parts.isEmpty ? facilityName : '$facilityName · ${parts.join(' / ')}';
  }

  factory CrewParkingLocation.fromJson(Map<String, dynamic> json) => CrewParkingLocation(
        facilityName: (json['facility_name'] as String?) ?? 'Assigned Facility',
        zone: json['zone'] as String?,
        row: json['row'] as String?,
        slotNumber: json['slot_number']?.toString(),
      );
}

class CrewSession {
  CrewSession({
    required this.sessionId,
    required this.ticketCode,
    required this.sessionStatus,
    this.registrationNumber,
    this.vehicleModel,
    this.vehicleColor,
    this.parkingLocation,
    this.inspectionPhotoUrls = const [],
  });

  final String sessionId;
  final String ticketCode;
  final String sessionStatus;
  final String? registrationNumber;
  final String? vehicleModel;
  final String? vehicleColor;
  final CrewParkingLocation? parkingLocation;
  final List<String> inspectionPhotoUrls;

  factory CrewSession.fromJson(Map<String, dynamic> json) {
    final loc = json['parking_location'];
    final photos = json['inspection_photo_urls'];
    return CrewSession(
      sessionId: json['session_id'] as String,
      ticketCode: (json['ticket_code'] as String?) ?? '',
      sessionStatus: (json['session_status'] as String?) ?? '',
      registrationNumber: json['registration_number'] as String?,
      vehicleModel: json['vehicle_model'] as String?,
      vehicleColor: json['vehicle_color'] as String?,
      parkingLocation: loc is Map<String, dynamic> ? CrewParkingLocation.fromJson(loc) : null,
      inspectionPhotoUrls: photos is List ? photos.map((e) => e.toString()).toList() : const [],
    );
  }
}

CrewTaskPhase mapCrewTaskPhase({
  required String sessionStatus,
  required String assignmentType,
  required String assignmentStatus,
}) {
  if (sessionStatus == 'COMPLETED') return CrewTaskPhase.completed;
  if (sessionStatus == 'CANCELLED') return CrewTaskPhase.cancelled;
  if (sessionStatus == 'PARKED') return CrewTaskPhase.parked;

  if (assignmentStatus == 'ASSIGNED') {
    return assignmentType == 'RETRIEVAL'
        ? CrewTaskPhase.retrievalRespond
        : CrewTaskPhase.collectionRespond;
  }

  return switch (sessionStatus) {
    'REQUESTED' || 'COLLECTION_ASSIGNED' => CrewTaskPhase.collectionInspection,
    'RECEIVED' || 'PARKING_ASSIGNED' => CrewTaskPhase.parkingConfirm,
    'RETRIEVAL_REQUESTED' || 'RETRIEVAL_ASSIGNED' => CrewTaskPhase.retrievalStart,
    'RETRIEVING' => CrewTaskPhase.retrievalMarkReady,
    'READY_FOR_PICKUP' => CrewTaskPhase.readyForPickup,
    _ => CrewTaskPhase.unknown,
  };
}

String? crewTaskGuidance(CrewTaskPhase phase, CrewParkingLocation? location) {
  final bay = location?.formattedBay;
  return switch (phase) {
    CrewTaskPhase.collectionRespond || CrewTaskPhase.collectionInspection =>
      'Meet guest at Main Entrance Arrival Lane to inspect and collect keys.',
    CrewTaskPhase.parkingConfirm =>
      bay == null ? 'Park the vehicle in the assigned bay.' : 'Park the vehicle in $bay.',
    CrewTaskPhase.parked =>
      bay == null ? 'Vehicle parked. Collection complete.' : 'Vehicle parked in $bay. Collection complete.',
    CrewTaskPhase.retrievalRespond || CrewTaskPhase.retrievalStart || CrewTaskPhase.retrievalMarkReady =>
      'Retrieve from ${bay ?? 'the assigned bay'} and bring the vehicle to the Main Pickup Desk.',
    CrewTaskPhase.readyForPickup => 'Verify the guest’s handover code at the Main Pickup Desk.',
    CrewTaskPhase.completed => 'Vehicle returned to the guest. Handover complete.',
    CrewTaskPhase.cancelled || CrewTaskPhase.unknown => null,
  };
}
