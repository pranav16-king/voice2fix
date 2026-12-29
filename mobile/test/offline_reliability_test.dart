import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/network/submission_sync_service.dart';
import 'package:swag_citizen_mobile/core/storage/offline_grievance_store.dart';
import 'package:swag_citizen_mobile/core/theme/app_tokens.dart';
import 'package:swag_citizen_mobile/features/chat/chat_models.dart';
import 'package:swag_citizen_mobile/features/chat/offline_status_chip.dart';

class _MockApiClient extends Mock implements ApiClient {}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues(<String, Object>{});
  });

  group('OfflineGrievanceStore persistence & restore', () {
    test('draft persists and restores across simulated app restart', () async {
      final prefs1 = await SharedPreferences.getInstance();
      final store1 = OfflineGrievanceStore(prefs: prefs1);

      const originalDraft = GrievanceDraft(
        draftId: 'DRF-20261229-0042',
        sessionId: 'SES-RESTART-1',
        version: 2,
        status: 'DRAFT_READY',
        language: 'mr',
        categoryId: 'cat_water_leak',
        category: 'Water Supply',
        subcategory: 'Pipeline leakage',
        department: 'Water Supply Department',
        description: 'Main pipeline leaking near bus stand.',
        location: 'Nanded Bus Stand',
        ward: 'Ward 7',
        urgency: DraftUrgency.high,
        missingDetails: <String>['landmark'],
        durationText: '3 days',
      );

      final savedRecord = OfflineDraftRecord.fromGrievanceDraft(
        originalDraft,
        userId: 'USR-100',
        status: GrievanceReliabilityStatus.draftSaved,
        conversationProgress: const <String, dynamic>{'step': 2},
        now: DateTime.utc(2026, 12, 29, 10, 0),
      );
      await store1.saveDraft(savedRecord);

      // Simulate app restart with a fresh SharedPreferences handle & store instance.
      final prefs2 = await SharedPreferences.getInstance();
      final store2 = OfflineGrievanceStore(prefs: prefs2);
      final restoredList = await store2.listDrafts(userId: 'USR-100');

      expect(restoredList, hasLength(1));
      final restored = restoredList.first;
      expect(restored.draftId, 'DRF-20261229-0042');
      expect(restored.userId, 'USR-100');
      expect(restored.category, 'Water Supply');
      expect(restored.subcategory, 'Pipeline leakage');
      expect(restored.description, 'Main pipeline leaking near bus stand.');
      expect(restored.location, 'Nanded Bus Stand');
      expect(restored.missingDetails, <String>['landmark']);
      expect(restored.submissionStatus, GrievanceReliabilityStatus.draftSaved);
      expect(restored.conversationProgress['step'], 2);
      expect(restored.updatedAt, DateTime.utc(2026, 12, 29, 10, 0));

      final restoredDraft = restored.toGrievanceDraft();
      expect(restoredDraft.draftId, 'DRF-20261229-0042');
      expect(restoredDraft.sessionId, 'SES-RESTART-1');
      expect(restoredDraft.version, 2);
      expect(restoredDraft.ward, 'Ward 7');
      expect(restoredDraft.urgency, DraftUrgency.high);
      expect(restoredDraft.durationText, '3 days');

      // Different user must not see another citizen's draft.
      expect(await store2.listDrafts(userId: 'USR-999'), isEmpty);
    });

    test('idempotency key is generated once and reused unchanged across retries',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final store = OfflineGrievanceStore(prefs: prefs);
      final api = _MockApiClient();
      var currentTime = DateTime.utc(2026, 12, 29, 12, 0);
      final seenKeys = <String>[];

      when(
        () => api.post<dynamic>(
          '/api/reliability/submissions/sync',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((invocation) async {
        final body = invocation.namedArguments[#data] as Map<String, dynamic>;
        seenKeys.add(body['idempotency_key'] as String);
        throw const ApiException(
          message: 'No network',
          isNetworkError: true,
        );
      });

      final pending1 = await store.enqueueOrGetPending(
        draftId: 'DRF-IDEM-1',
        userId: 'USR-1',
        payload: const <String, dynamic>{
          'category': 'Roads',
          'description': 'Pothole near school',
          'location': 'Shivaji Nagar',
        },
      );
      final pending2 = await store.enqueueOrGetPending(
        draftId: 'DRF-IDEM-1',
        userId: 'USR-1',
        payload: const <String, dynamic>{
          'category': 'Roads',
          'description': 'Pothole near school',
          'location': 'Shivaji Nagar',
        },
      );

      expect(pending1.idempotencyKey, isNotEmpty);
      expect(pending1.idempotencyKey.startsWith('GRV-'), isFalse);
      expect(pending2.idempotencyKey, pending1.idempotencyKey);

      final service = SubmissionSyncService(
        store: store,
        api: api,
        clock: () => currentTime,
        autoScheduleRetries: false,
      );
      addTearDown(service.dispose);

      await service.syncSubmission(pending1);
      currentTime = currentTime.add(const Duration(seconds: 5));
      await service.retryNow(pending1.idempotencyKey);

      expect(seenKeys, hasLength(2));
      expect(seenKeys[0], pending1.idempotencyKey);
      expect(seenKeys[1], pending1.idempotencyKey);

      final reloaded =
          await store.getPendingByIdempotencyKey(pending1.idempotencyKey);
      expect(reloaded, isNotNull);
      expect(reloaded!.attemptCount, 2);
      expect(reloaded.idempotencyKey, pending1.idempotencyKey);
      expect(reloaded.serverTicketId, isNull);
    });
  });

  group('SubmissionSyncService reliability guarantees', () {
    test('single-flight lock prevents duplicate concurrent submission calls',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final store = OfflineGrievanceStore(prefs: prefs);
      final api = _MockApiClient();
      final completer = Completer<Response<dynamic>>();
      var postCalls = 0;

      when(
        () => api.post<dynamic>(
          '/api/reliability/submissions/sync',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((_) {
        postCalls++;
        return completer.future;
      });

      final pending = await store.enqueueOrGetPending(
        draftId: 'DRF-SF-1',
        userId: 'USR-1',
        payload: const <String, dynamic>{
          'category': 'Water Supply',
          'description': 'Broken valve',
        },
      );

      final service = SubmissionSyncService(
        store: store,
        api: api,
        autoScheduleRetries: false,
      );
      addTearDown(service.dispose);

      final futureA = service.syncSubmission(pending);
      final futureB = service.syncSubmission(pending);
      expect(service.isInFlight(pending.idempotencyKey), isTrue);

      await Future<void>.delayed(const Duration(milliseconds: 20));
      expect(postCalls, 1);

      completer.complete(
        Response<dynamic>(
          requestOptions: RequestOptions(path: '/api/reliability/submissions/sync'),
          statusCode: 200,
          data: const <String, dynamic>{
            'ticket_id': 'GRV-2026-00991',
            'department': 'Water Supply Department',
          },
        ),
      );

      final results = await Future.wait(<Future<SubmissionSyncResult>>[
        futureA,
        futureB,
      ]);
      expect(postCalls, 1);
      expect(results[0].confirmed, isTrue);
      expect(results[1].confirmed, isTrue);
      expect(results[0].ticketId, 'GRV-2026-00991');
      expect(results[1].ticketId, 'GRV-2026-00991');
      expect(service.isInFlight(pending.idempotencyKey), isFalse);
    });

    test('offline failure preserves PENDING_SYNC with no fake GRV ID', () async {
      final prefs = await SharedPreferences.getInstance();
      final store = OfflineGrievanceStore(prefs: prefs);
      final api = _MockApiClient();
      final fixedNow = DateTime.utc(2026, 12, 29, 14, 0);

      await store.saveDraft(
        OfflineDraftRecord(
          draftId: 'DRF-OFF-1',
          userId: 'USR-1',
          category: 'Sanitation',
          subcategory: 'Garbage pickup',
          description: 'Overflowing bin near market.',
          location: 'Main Market',
          requiredFields: const <String, dynamic>{},
          attachments: const <Map<String, dynamic>>[],
          conversationProgress: const <String, dynamic>{},
          updatedAt: fixedNow,
          submissionStatus: GrievanceReliabilityStatus.draftSaved,
          missingDetails: const <String>[],
        ),
      );

      when(
        () => api.post<dynamic>(
          '/api/reliability/submissions/sync',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenThrow(
        const ApiException(
          message: 'Unable to reach server.',
          isNetworkError: true,
        ),
      );

      final pending = await store.enqueueOrGetPending(
        draftId: 'DRF-OFF-1',
        userId: 'USR-1',
        payload: const <String, dynamic>{
          'category': 'Sanitation',
          'description': 'Overflowing bin near market.',
        },
      );

      final service = SubmissionSyncService(
        store: store,
        api: api,
        clock: () => fixedNow,
        autoScheduleRetries: false,
      );
      addTearDown(service.dispose);

      final statuses = <ConnectionStatus>[];
      final sub = service.connectionStatusStream.listen(statuses.add);
      addTearDown(sub.cancel);

      final result = await service.syncSubmission(pending);
      await Future<void>.delayed(Duration.zero);

      expect(result.confirmed, isFalse);
      expect(result.ticketId, isNull);
      expect(result.status, GrievanceReliabilityStatus.pendingSync);
      expect(result.message, ReliabilityMessages.offlineSaved);
      expect(service.connectionStatus.value, ConnectionStatus.offline);
      expect(statuses, contains(ConnectionStatus.offline));

      final storedPending =
          await store.getPendingByIdempotencyKey(pending.idempotencyKey);
      expect(storedPending, isNotNull);
      expect(storedPending!.status, GrievanceReliabilityStatus.pendingSync);
      expect(storedPending.serverTicketId, isNull);
      expect(storedPending.attemptCount, 1);
      expect(storedPending.lastRetryAt, fixedNow);
      expect(storedPending.nextRetryAt, fixedNow.add(const Duration(seconds: 2)));
      expect(storedPending.idempotencyKey.startsWith('GRV-'), isFalse);

      final storedDraft = await store.getDraft('DRF-OFF-1');
      expect(storedDraft!.submissionStatus, GrievanceReliabilityStatus.offline);
    });

    test(
        'confirmed HTTP 200 with ticket_id clears pending entry; HTTP 200 without ticket_id keeps it',
        () async {
      final prefs = await SharedPreferences.getInstance();
      final store = OfflineGrievanceStore(prefs: prefs);
      final api = _MockApiClient();
      var callNum = 0;

      when(
        () => api.post<dynamic>(
          '/api/reliability/submissions/sync',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).thenAnswer((_) async {
        callNum++;
        if (callNum == 1) {
          return Response<dynamic>(
            requestOptions:
                RequestOptions(path: '/api/reliability/submissions/sync'),
            statusCode: 200,
            data: const <String, dynamic>{'ok': true},
          );
        }
        return Response<dynamic>(
          requestOptions:
              RequestOptions(path: '/api/reliability/submissions/sync'),
          statusCode: 200,
          data: const <String, dynamic>{
            'ticket_id': 'GRV-2026-12345',
            'department': 'PWD',
          },
        );
      });

      await store.saveDraft(
        OfflineDraftRecord(
          draftId: 'DRF-CONF-1',
          userId: 'USR-1',
          category: 'Roads',
          subcategory: 'Pothole',
          description: 'Deep pothole',
          location: 'Station Road',
          requiredFields: const <String, dynamic>{},
          attachments: const <Map<String, dynamic>>[],
          conversationProgress: const <String, dynamic>{},
          updatedAt: DateTime.utc(2026, 12, 29, 15, 0),
          submissionStatus: GrievanceReliabilityStatus.pendingSync,
          missingDetails: const <String>[],
        ),
      );

      final pending = await store.enqueueOrGetPending(
        draftId: 'DRF-CONF-1',
        userId: 'USR-1',
        payload: const <String, dynamic>{'category': 'Roads'},
      );

      final service = SubmissionSyncService(
        store: store,
        api: api,
        autoScheduleRetries: false,
      );
      addTearDown(service.dispose);

      // First response lacks ticket_id -> MUST remain pending.
      final unconfirmed = await service.syncSubmission(pending);
      expect(unconfirmed.confirmed, isFalse);
      expect(unconfirmed.ticketId, isNull);
      expect(
        await store.getPendingByIdempotencyKey(pending.idempotencyKey),
        isNotNull,
      );

      // Second response returns HTTP 200 with ticket_id -> clears pending entry.
      final confirmed = await service.retryNow(pending.idempotencyKey);
      expect(confirmed.confirmed, isTrue);
      expect(confirmed.ticketId, 'GRV-2026-12345');
      expect(confirmed.status, GrievanceReliabilityStatus.submitted);
      expect(
        confirmed.message,
        ReliabilityMessages.submittedSuccessWithTicket('GRV-2026-12345'),
      );
      expect(
        await store.getPendingByIdempotencyKey(pending.idempotencyKey),
        isNull,
      );
      expect(await store.listDrafts(userId: 'USR-1'), isEmpty);
      final submittedDraft = await store.getDraft('DRF-CONF-1');
      expect(
        submittedDraft!.submissionStatus,
        GrievanceReliabilityStatus.submitted,
      );
    });

    test('exponential backoff follows 2s, 4s, 8s, 16s... capped at 5 min', () {
      expect(SubmissionSyncService.computeBackoff(0), const Duration(seconds: 2));
      expect(SubmissionSyncService.computeBackoff(1), const Duration(seconds: 2));
      expect(SubmissionSyncService.computeBackoff(2), const Duration(seconds: 4));
      expect(SubmissionSyncService.computeBackoff(3), const Duration(seconds: 8));
      expect(SubmissionSyncService.computeBackoff(4), const Duration(seconds: 16));
      expect(SubmissionSyncService.computeBackoff(5), const Duration(seconds: 32));
      expect(SubmissionSyncService.computeBackoff(6), const Duration(seconds: 64));
      expect(SubmissionSyncService.computeBackoff(7), const Duration(seconds: 128));
      expect(SubmissionSyncService.computeBackoff(8), const Duration(seconds: 256));
      expect(SubmissionSyncService.computeBackoff(9), const Duration(minutes: 5));
      expect(SubmissionSyncService.computeBackoff(20), const Duration(minutes: 5));
    });

    testWidgets('OfflineStatusChip renders all 8 required labels', (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: ThemeData(extensions: const <ThemeExtension<dynamic>>[AppColors.blue]),
          home: Scaffold(
            body: Column(
              children: GrievanceReliabilityStatus.values
                  .map((s) => OfflineStatusChip(status: s))
                  .toList(growable: false),
            ),
          ),
        ),
      );
      await tester.pump();

      for (final expected in const <String>[
        'Draft Saved',
        'Offline',
        'Pending Submission',
        'Synchronizing',
        'Submitted Successfully',
        'Awaiting Your Reply',
        'Reminder Received',
        'Human Follow-up Required',
      ]) {
        expect(find.text(expected), findsOneWidget);
      }
    });
  });
}
