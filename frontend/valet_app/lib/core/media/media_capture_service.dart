import 'dart:typed_data';
import 'package:image_picker/image_picker.dart';

class CapturedInspectionPhoto {
  CapturedInspectionPhoto({required this.bytes, required this.filename});

  factory CapturedInspectionPhoto.fromPicker(Uint8List bytes, String filename) {
    // The Android picker can recompress opaque PNG images as JPEG while
    // preserving the original filename suffix.
    final isJpeg = bytes.length >= 3 &&
        bytes[0] == 0xff &&
        bytes[1] == 0xd8 &&
        bytes[2] == 0xff;
    final lowerName = filename.toLowerCase();
    if (isJpeg && !lowerName.endsWith('.jpg') && !lowerName.endsWith('.jpeg')) {
      filename = 'inspection.jpg';
    }
    return CapturedInspectionPhoto(
      bytes: bytes,
      filename: filename.isNotEmpty ? filename : 'inspection.jpg',
    );
  }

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
    return CapturedInspectionPhoto.fromPicker(await file.readAsBytes(), file.name);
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
