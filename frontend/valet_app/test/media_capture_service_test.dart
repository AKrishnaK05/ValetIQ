import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:valetiq_valet_app/core/media/media_capture_service.dart';

void main() {
  test('normalizes a gallery PNG suffix when Android returns JPEG bytes', () {
    final bytes = Uint8List.fromList([0xff, 0xd8, 0xff, 0xe0]);
    final photo = CapturedInspectionPhoto.fromPicker(bytes, 'scaled_car.png');

    expect(photo.filename, 'inspection.jpg');
    expect(photo.bytes, same(bytes));
  });

  test('preserves the filename when the picker returns PNG bytes', () {
    final bytes = Uint8List.fromList([0x89, 0x50, 0x4e, 0x47]);
    final photo = CapturedInspectionPhoto.fromPicker(bytes, 'car.png');

    expect(photo.filename, 'car.png');
    expect(photo.bytes, same(bytes));
  });
}
