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

class CrewAssignment {
  CrewAssignment({
    required this.assignmentId,
    required this.sessionId,
    required this.ticketCode,
    required this.assignmentType,
    required this.assignmentStatus,
    this.registrationNumber,
    this.vehicleModel,
    this.vehicleColor,
  });

  final String assignmentId;
  final String sessionId;
  final String ticketCode;
  final String assignmentType;
  final String assignmentStatus;
  final String? registrationNumber;
  final String? vehicleModel;
  final String? vehicleColor;

  factory CrewAssignment.fromJson(Map<String, dynamic> json) => CrewAssignment(
        assignmentId: json['assignment_id'] as String,
        sessionId: json['session_id'] as String,
        ticketCode: (json['ticket_code'] as String?) ?? 'TICKET',
        assignmentType: (json['assignment_type'] as String?) ?? 'COLLECTION',
        assignmentStatus: (json['assignment_status'] as String?) ?? 'ASSIGNED',
        registrationNumber: json['registration_number'] as String?,
        vehicleModel: json['vehicle_model'] as String?,
        vehicleColor: json['vehicle_color'] as String?,
      );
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

  String get formattedBay {
    final parts = [
      if (zone != null && zone!.isNotEmpty) zone!,
      if (row != null && row!.isNotEmpty) row!,
      if (slotNumber != null && slotNumber!.isNotEmpty) 'Slot $slotNumber',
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

  if (assignmentStatus == 'ASSIGNED') {
    return assignmentType == 'RETRIEVAL'
        ? CrewTaskPhase.retrievalRespond
        : CrewTaskPhase.collectionRespond;
  }

  return switch (sessionStatus) {
    'REQUESTED' || 'COLLECTION_ASSIGNED' => CrewTaskPhase.collectionInspection,
    'RECEIVED' || 'PARKING_ASSIGNED' => CrewTaskPhase.parkingConfirm,
    'PARKED' => CrewTaskPhase.parked,
    'RETRIEVAL_REQUESTED' || 'RETRIEVAL_ASSIGNED' => CrewTaskPhase.retrievalStart,
    'RETRIEVING' => CrewTaskPhase.retrievalMarkReady,
    'READY_FOR_PICKUP' => CrewTaskPhase.readyForPickup,
    _ => CrewTaskPhase.unknown,
  };
}
