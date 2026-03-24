import 'package:flutter_test/flutter_test.dart';

import 'package:homtaxkbulkmaker_mobile/main.dart';

void main() {
  test('App class smoke test', () {
    const HometaxNativeApp app = HometaxNativeApp();
    expect(app, isNotNull);
  });
}
