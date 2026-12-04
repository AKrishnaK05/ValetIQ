import 'dart:typed_data';
import 'package:image_picker/image_picker.dart';

class CapturedInspectionPhoto {
  CapturedInspectionPhoto({required this.bytes, required this.filename});

  final Uint8List bytes;
  final String filename;
}

abstract class CrewMediaCaptureService {
  Future<CapturedInspectionPhoto?> captureFromCamera();
  Future<CapturedInspectionPhoto?> pickFromGallery();
}

class ImagePickerCrewMediaService implements CrewMediaCaptureService {
  final ImagePicker _picker = ImagePicker();

  @override
  Future<CapturedInspectionPhoto?> captureFromCamera() => _pick(ImageSource.camera);

  @override
  Future<CapturedInspectionPhoto?> pickFromGallery() => _pick(ImageSource.gallery);

  Future<CapturedInspectionPhoto?> _pick(ImageSource source) async {
    final file = await _picker.pickImage(
      source: source,
      maxWidth: 1600,
      maxHeight: 1600,
      imageQuality: 85,
    );
    if (file == null) return null;
    final bytes = await file.readAsBytes();
    return CapturedInspectionPhoto(
      bytes: bytes,
      filename: file.name.isNotEmpty ? file.name : 'inspection.jpg',
    );
  }
}

class StubCrewMediaService implements CrewMediaCaptureService {
  StubCrewMediaService({this.photo});
  CapturedInspectionPhoto? photo;

  @override
  Future<CapturedInspectionPhoto?> captureFromCamera() async => photo;

  @override
  Future<CapturedInspectionPhoto?> pickFromGallery() async => photo;
}
