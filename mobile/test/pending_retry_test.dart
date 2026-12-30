import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/network/submission_sync_service.dart';
import 'package:swag_citizen_mobile/core/storage/offline_grievance_store.dart';

class _MockApiClient extends Mock implements ApiClient {}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('reopening ignores the backoff wait, and retries stop after the limit', () async {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    final store = OfflineGrievanceStore(prefs: await SharedPreferences.getInstance());
    final api = _MockApiClient();
    final keys = <String>[];
    when(
      () => api.post<dynamic>(
        any(),
        data: any(named: 'data'),
        queryParameters: any(named: 'queryParameters'),
        options: any(named: 'options'),
        cancelToken: any(named: 'cancelToken'),
      ),
    ).thenAnswer((invocation) async {
      keys.add((invocation.namedArguments[#data] as Map<String, dynamic>)['idempotency_key'] as String);
      throw const ApiException(message: 'No network', isNetworkError: true);
    });
    final service = SubmissionSyncService(store: store, api: api, autoScheduleRetries: false);
    addTearDown(service.dispose);
    final queued = await store.enqueueOrGetPending(
      draftId: 'DRF-1',
      userId: 'USR-1',
      payload: const <String, dynamic>{'category': 'Roads'},
    );

    await service.syncSubmission(queued);
    expect(await service.retryAllPending(), isEmpty); // still waiting out the backoff
    expect(await service.retryAllPending(ignoreBackoff: true), hasLength(1));

    for (var i = 0; i < SubmissionSyncService.maxAutoAttempts + 3; i++) {
      await service.retryAllPending(ignoreBackoff: true);
    }
    expect(keys.length, SubmissionSyncService.maxAutoAttempts);
    expect(keys.toSet(), <String>{queued.idempotencyKey});
    // the complaint is kept for a manual retry
    expect(await store.getPendingByIdempotencyKey(queued.idempotencyKey), isNotNull);
  });
}
