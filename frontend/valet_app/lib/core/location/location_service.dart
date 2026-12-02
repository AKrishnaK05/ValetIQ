import 'package:geolocator/geolocator.dart';

enum CrewGpsPermissionState {
  granted,
  denied,
  deniedForever,
  serviceDisabled,
}

class CrewLocationSnapshot {
  CrewLocationSnapshot({
    required this.latitude,
    required this.longitude,
    required this.accuracyMeters,
    required this.capturedAt,
  });

  final double latitude;
  final double longitude;
  final double accuracyMeters;
  final DateTime capturedAt;
}

abstract class CrewLocationService {
  Future<CrewGpsPermissionState> checkStatus();
  Future<CrewGpsPermissionState> requestPermission();
  Future<CrewLocationSnapshot?> getCurrentPosition();
}

class GeolocatorCrewLocationService implements CrewLocationService {
  @override
  Future<CrewGpsPermissionState> checkStatus() async {
    final enabled = await Geolocator.isLocationServiceEnabled();
    if (!enabled) return CrewGpsPermissionState.serviceDisabled;
    final perm = await Geolocator.checkPermission();
    return _mapPerm(perm);
  }

  @override
  Future<CrewGpsPermissionState> requestPermission() async {
    final enabled = await Geolocator.isLocationServiceEnabled();
    if (!enabled) return CrewGpsPermissionState.serviceDisabled;
    final perm = await Geolocator.requestPermission();
    return _mapPerm(perm);
  }

  @override
  Future<CrewLocationSnapshot?> getCurrentPosition() async {
    final status = await checkStatus();
    if (status != CrewGpsPermissionState.granted) return null;
    final pos = await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(
        accuracy: LocationAccuracy.high,
        timeLimit: Duration(seconds: 8),
      ),
    );
    return CrewLocationSnapshot(
      latitude: pos.latitude,
      longitude: pos.longitude,
      accuracyMeters: pos.accuracy,
      capturedAt: pos.timestamp,
    );
  }

  CrewGpsPermissionState _mapPerm(LocationPermission perm) {
    return switch (perm) {
      LocationPermission.always || LocationPermission.whileInUse => CrewGpsPermissionState.granted,
      LocationPermission.deniedForever => CrewGpsPermissionState.deniedForever,
      LocationPermission.denied || LocationPermission.unableToDetermine => CrewGpsPermissionState.denied,
    };
  }
}

class StubCrewLocationService implements CrewLocationService {
  StubCrewLocationService({
    this.status = CrewGpsPermissionState.denied,
    this.snapshot,
  });

  CrewGpsPermissionState status;
  CrewLocationSnapshot? snapshot;

  @override
  Future<CrewGpsPermissionState> checkStatus() async => status;

  @override
  Future<CrewGpsPermissionState> requestPermission() async => status;

  @override
  Future<CrewLocationSnapshot?> getCurrentPosition() async =>
      status == CrewGpsPermissionState.granted ? snapshot : null;
}
