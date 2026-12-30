import 'package:flutter_test/flutter_test.dart';
import 'package:swag_citizen_mobile/features/chat/draft_location.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';

void main() {
  test('manual location does not transmit stale GPS coordinates', () {
    const place = DraftLocation('Taluka', 'Locality');
    expect(place.fields, {
      'broad_location_taluka': 'Taluka',
      'broad_location_locality': 'Locality',
    });
    expect(place.label, 'Locality, Taluka');
  });

  test('coordinates survive the draft API round trip and manual replacement',
      () {
    const place = DraftLocation('Taluka', 'Locality',
        latitude: 20.123456, longitude: 76.111111);
    final draft =
        GrievanceDraft.fromJson({'location': place.label, ...place.fields});
    expect(draft.latitude, place.latitude);
    expect(draft.longitude, place.longitude);
    expect(draft.broadLocationTaluka, place.taluka);
    expect(draft.broadLocationLocality, place.locality);
    final manual = GrievanceDraft.fromJson(
        {'location': 'New town', 'latitude': null, 'longitude': null},
        previous: draft);
    expect(manual.latitude, isNull);
    expect(manual.longitude, isNull);
  });
}
