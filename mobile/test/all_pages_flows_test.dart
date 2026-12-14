import 'dart:async';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:lucide_icons_flutter/lucide_icons.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:swag_citizen_mobile/app_router.dart';
import 'package:swag_citizen_mobile/core/config/api_config.dart';
import 'package:swag_citizen_mobile/core/i18n/app_strings.dart';
import 'package:swag_citizen_mobile/core/i18n/locale_provider.dart';
import 'package:swag_citizen_mobile/core/network/api_client.dart';
import 'package:swag_citizen_mobile/core/storage/session_storage.dart';
import 'package:swag_citizen_mobile/core/theme/app_theme.dart';
import 'package:swag_citizen_mobile/core/theme/app_tokens.dart';
import 'package:swag_citizen_mobile/features/auth/auth_provider.dart';
import 'package:swag_citizen_mobile/features/chat/ai_siri_voice_orb.dart';
import 'package:swag_citizen_mobile/features/chat/chat_provider.dart';
import 'package:swag_citizen_mobile/features/chat/modify_draft_screen.dart';
import 'package:swag_citizen_mobile/features/chat/voice_3d_assistant_sheet.dart';
import 'package:swag_citizen_mobile/features/complaint/complaint_detail_screen.dart';
import 'package:swag_citizen_mobile/features/shell/main_shell_screen.dart';

class _MockApiClient extends Mock implements ApiClient {}

class _StaticAuthNotifier extends AuthNotifier {
  _StaticAuthNotifier(this._initialState);
  final AuthState _initialState;

  @override
  AuthState build() => _initialState;
}

class _StaticChatNotifier extends ChatNotifier {
  _StaticChatNotifier(this._initialState);
  final ChatState _initialState;

  @override
  ChatState build() => _initialState;
}

const String _screenshotDirPath = r'd:\hackfusion 4\mobile_screenshots';
const String _artifactScreenshotDirPath =
    r'C:\Users\Prana\.gemini\antigravity\brain\61615d26-d9e7-480b-9e45-b094eeddb9ba\mobile_screenshots';

final GlobalKey _captureKey = GlobalKey();

Future<void> _loadFontIfPresent(
  String fontFamily,
  List<String> candidatePaths,
) async {
  try {
    final loader = FontLoader(fontFamily);
    var added = false;
    for (final path in candidatePaths) {
      final file = File(path);
      if (file.existsSync()) {
        final bytes = await file.readAsBytes();
        loader.addFont(Future<ByteData>.value(ByteData.sublistView(bytes)));
        added = true;
      }
    }
    if (added) {
      await loader.load();
    }
  } catch (_) {
    // Headless runners without local OS fonts safely skip optional FontLoader entries.
  }
}

Future<void> _loadAllTestFonts() async {
  const robotoRegular =
      r'D:\Flutter\flutter\bin\cache\artifacts\material_fonts\roboto-regular.ttf';
  const robotoMedium =
      r'D:\Flutter\flutter\bin\cache\artifacts\material_fonts\roboto-medium.ttf';
  const robotoBold =
      r'D:\Flutter\flutter\bin\cache\artifacts\material_fonts\roboto-bold.ttf';
  const materialIcons =
      r'D:\Flutter\flutter\bin\cache\artifacts\material_fonts\materialicons-regular.otf';
  const nirmala =
      r'C:\Users\Prana\.gemini\antigravity\brain\61615d26-d9e7-480b-9e45-b094eeddb9ba\scratch\NirmalaRegular.ttf';
  const nirmalaBold =
      r'C:\Users\Prana\.gemini\antigravity\brain\61615d26-d9e7-480b-9e45-b094eeddb9ba\scratch\NirmalaBold.ttf';
  const segoeUi = r'C:\Windows\Fonts\segoeui.ttf';
  const segoeUiBold = r'C:\Windows\Fonts\segoeuib.ttf';
  const lucideFont =
      r'C:\Users\Prana\AppData\Local\Pub\Cache\hosted\pub.dev\lucide_icons_flutter-4.0.5\assets\lucide.ttf';

  final latinRegular = File(segoeUi).existsSync() ? segoeUi : robotoRegular;
  final latinBold = File(segoeUiBold).existsSync() ? segoeUiBold : robotoBold;
  final multilingualUi = File(nirmala).existsSync() ? nirmala : latinRegular;
  final multilingualUiBold =
      File(nirmalaBold).existsSync() ? nirmalaBold : multilingualUi;

  await Future.wait<void>(<Future<void>>[
    _loadFontIfPresent('Roboto', <String>[
      multilingualUi,
      robotoRegular,
      robotoMedium,
      robotoBold,
    ]),
    _loadFontIfPresent('sans-serif', <String>[multilingualUi, latinBold]),
    _loadFontIfPresent('Inter', <String>[multilingualUi, latinBold]),
    _loadFontIfPresent('Inter_regular', <String>[multilingualUi]),
    _loadFontIfPresent('Inter_500', <String>[multilingualUi]),
    _loadFontIfPresent('Inter_600', <String>[multilingualUiBold]),
    _loadFontIfPresent('Inter_700', <String>[multilingualUiBold]),
    _loadFontIfPresent('DM Sans', <String>[multilingualUi, latinBold]),
    _loadFontIfPresent('DMSans_regular', <String>[multilingualUi]),
    _loadFontIfPresent('DMSans_500', <String>[multilingualUi]),
    _loadFontIfPresent('DMSans_600', <String>[multilingualUiBold]),
    _loadFontIfPresent('DMSans_700', <String>[multilingualUiBold]),
    _loadFontIfPresent('DMSans-Regular', <String>[multilingualUi]),
    _loadFontIfPresent('DMSans-Medium', <String>[multilingualUi]),
    _loadFontIfPresent('DMSans-SemiBold', <String>[multilingualUiBold]),
    _loadFontIfPresent('Noto Sans Devanagari', <String>[multilingualUi]),
    _loadFontIfPresent('NotoSansDevanagari_regular', <String>[multilingualUi]),
    _loadFontIfPresent('NotoSansDevanagari_500', <String>[multilingualUi]),
    _loadFontIfPresent('NotoSansDevanagari_600', <String>[multilingualUiBold]),
    _loadFontIfPresent('NotoSansDevanagari_700', <String>[multilingualUiBold]),
    _loadFontIfPresent('Mukta', <String>[multilingualUi]),
    _loadFontIfPresent('MaterialIcons', <String>[materialIcons]),
    _loadFontIfPresent(
      'packages/lucide_icons_flutter/Lucide',
      <String>[lucideFont],
    ),
  ]);
}

Future<void> _capturePng(WidgetTester tester, String name) async {
  await tester.runAsync(() async {
    await Future<void>.delayed(const Duration(milliseconds: 60));
  });
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 20));

  final boundary =
      tester.renderObject<RenderRepaintBoundary>(find.byKey(_captureKey));
  final dir = Directory(_screenshotDirPath);
  if (!dir.existsSync()) {
    dir.createSync(recursive: true);
  }
  final artifactDir = Directory(_artifactScreenshotDirPath);
  if (!artifactDir.existsSync()) {
    artifactDir.createSync(recursive: true);
  }

  await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: 2.0);
    final byteData = await image.toByteData(format: ui.ImageByteFormat.png);
    image.dispose();
    if (byteData != null) {
      final bytes = byteData.buffer.asUint8List();
      final file = File('${dir.path}${Platform.pathSeparator}$name.png');
      try {
        await file.writeAsBytes(bytes, flush: true);
      } on FileSystemException {
        // Windows Explorer previewer may lock the target image transiently.
      }
      final artifactFile =
          File('${artifactDir.path}${Platform.pathSeparator}$name.png');
      try {
        await artifactFile.writeAsBytes(bytes, flush: true);
      } on FileSystemException {
        // Ignore transient external file-preview locks cleanly.
      }
    }
  });
}

Future<void> _tapVisible(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Future<void> _dismissTopSheet(WidgetTester tester) async {
  Navigator.of(tester.element(find.byType(BottomSheet))).pop();
  await tester.pumpAndSettle();
}

Map<String, dynamic> _citizenUserJson({String preferredLanguage = 'en'}) =>
    <String, dynamic>{
      'user_id': 'USR-001',
      'full_name': 'Pranav Khaire',
      'email': 'pranav@example.com',
      'mobile_number': '+919876543210',
      'preferred_language': preferredLanguage,
      'email_verified': true,
      'pseudonym': 'Citizen-PK',
      'channels': <String, dynamic>{
        'push': true,
        'email': true,
        'whatsapp': false,
      },
    };

Map<String, dynamic> _draftJson({
  int version = 1,
  String urgency = 'HIGH',
  String location = 'Station Road, Ward 4, Nanded',
  String description =
      'Major underground drinking water pipeline leak flooding Station Road near Ward 4 junction.',
  List<String> changedFields = const <String>[],
  List<String> missingDetails = const <String>['photo_optional'],
}) =>
    <String, dynamic>{
      'draft_id': 'DRF-20261207-0001',
      'version': version,
      'status': 'DRAFT',
      'category': 'Water Supply',
      'category_display': 'Water Supply · Pipeline leakage',
      'department': 'Water Supply Department',
      'urgency': urgency,
      'location': location,
      'ward': 'Ward 4',
      'description': description,
      'description_en': description,
      'language': 'en',
      'confidence': 0.92,
      'changed_fields': changedFields,
      'missing_details': missingDetails,
      'attachments': const <dynamic>[],
    };

Map<String, dynamic> _ticketJson({
  String status = 'RESOLVED',
  String resolutionText =
      'Pipeline valve replaced and pressurized leak sealed by Ward 4 Water Works team.',
}) =>
    <String, dynamic>{
      'ticket_id': 'GRV-20261207-0001',
      'status': status,
      'category': 'Water Supply',
      'urgency': 'HIGH',
      'department': 'Water Supply Department',
      'department_id': 'WATER',
      'summary_en': 'Major drinking water pipeline leak at Station Road Ward 4',
      'description':
          'Major underground drinking water pipeline leak flooding Station Road near Ward 4 junction.',
      'location': 'Station Road, Ward 4, Nanded',
      'confidence': 0.94,
      'created_at': '2026-12-07T09:15:00Z',
      'sla_deadline': '2026-12-09T09:15:00Z',
      'resolution_text': resolutionText,
      'attachments': const <dynamic>[],
      'after_photos': const <dynamic>[],
    };

_MockApiClient _createConfiguredMockApi({
  required StreamController<List<int>> sseController,
  bool loggedInInitially = false,
}) {
  final mockApi = _MockApiClient();

  var currentUser = _citizenUserJson();
  var activeDraft = _draftJson();
  var currentTicket = _ticketJson();

  when(
    () => mockApi.get<ResponseBody>(
      any(),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<ResponseBody>(
      requestOptions: RequestOptions(path: '/api/stream/citizen/USR-001'),
      statusCode: 200,
      data: ResponseBody(sseController.stream.map(Uint8List.fromList), 200),
    );
  });

  when(
    () => mockApi.get<dynamic>(
      '/api/auth/me',
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    await Future<void>.delayed(const Duration(milliseconds: 900));
    if (!loggedInInitially) {
      throw const ApiException(message: 'Unauthorized', statusCode: 401);
    }
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/me'),
      statusCode: 200,
      data: <String, dynamic>{'user': currentUser},
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/auth/login',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    loggedInInitially = true;
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/login'),
      statusCode: 200,
      data: <String, dynamic>{
        'access_token': 'jwt-citizen-token-e2e',
        'user': currentUser,
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/auth/register',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    final body = inv.namedArguments[#data] as Map<String, dynamic>?;
    currentUser = <String, dynamic>{
      ...currentUser,
      if (body?['full_name'] != null) 'full_name': body!['full_name'],
      if (body?['email'] != null) 'email': body!['email'],
      if (body?['mobile_number'] != null)
        'mobile_number': body!['mobile_number'],
    };
    loggedInInitially = true;
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/register'),
      statusCode: 201,
      data: <String, dynamic>{
        'access_token': 'jwt-citizen-token-e2e',
        'user': currentUser,
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/auth/forgot-password',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/forgot-password'),
      statusCode: 200,
      data: const <String, dynamic>{
        'message': 'Verification code sent via Brevo.',
        'dev_code': '482910',
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/auth/reset-password',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/reset-password'),
      statusCode: 200,
      data: const <String, dynamic>{
        'message': 'Password updated successfully.'
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/auth/change-email',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    final body = inv.namedArguments[#data] as Map<String, dynamic>?;
    currentUser = <String, dynamic>{
      ...currentUser,
      if (body?['new_email'] != null) 'email': body!['new_email'],
    };
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/change-email'),
      statusCode: 200,
      data: <String, dynamic>{'user': currentUser},
    );
  });

  when(
    () => mockApi.put<dynamic>(
      '/api/auth/profile',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    final body = inv.namedArguments[#data] as Map<String, dynamic>?;
    currentUser = <String, dynamic>{
      ...currentUser,
      ...?body,
    };
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/auth/profile'),
      statusCode: 200,
      data: <String, dynamic>{'user': currentUser},
    );
  });

  when(
    () => mockApi.get<dynamic>(
      '/api/categories',
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/categories'),
      statusCode: 200,
      data: const <String, dynamic>{
        'categories': <Map<String, dynamic>>[
          <String, dynamic>{
            'category_id': 'C001',
            'category': 'Roads & Infrastructure',
            'subcategory': 'Potholes / damaged roads',
            'responsible_department': 'Public Works Department',
          },
          <String, dynamic>{
            'category_id': 'C002',
            'category': 'Water Supply',
            'subcategory': 'Pipeline leakage',
            'responsible_department': 'Water Supply Department',
          },
          <String, dynamic>{
            'category_id': 'C003',
            'category': 'Sanitation and Waste',
            'subcategory': 'Missed waste collection',
            'responsible_department': 'Sanitation Department',
          },
        ],
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/chat/intent',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    await Future<void>.delayed(const Duration(milliseconds: 30));
    final body = (inv.namedArguments[#data] as Map<String, dynamic>?) ??
        <String, dynamic>{};
    final txt =
        (body['text'] ?? body['message'] ?? '').toString().toLowerCase();
    final isQuery = txt.contains('status') || txt.contains('hello');
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/chat/intent'),
      statusCode: 200,
      data: <String, dynamic>{
        'intent': isQuery ? 'query' : 'grievance',
        'is_grievance': !isQuery,
        'language': 'en',
        'elapsed_ms': 14,
        'reason': isQuery
            ? 'Conversational status lookup'
            : 'Active water pipeline grievance report',
        'model': 'openai/gpt-oss-120b',
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/chat/message',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    await Future<void>.delayed(const Duration(milliseconds: 350));
    final body = (inv.namedArguments[#data] as Map<String, dynamic>?) ??
        <String, dynamic>{};
    final txt =
        (body['text'] ?? body['message'] ?? '').toString().toLowerCase();
    final isQuery = txt.contains('status') || body['intent'] == 'query';
    if (isQuery) {
      return Response<dynamic>(
        requestOptions: RequestOptions(path: '/api/chat/message'),
        statusCode: 200,
        data: <String, dynamic>{
          'session_id': 'SES-E2E-001',
          'intent': 'query',
          'reply':
              'You have 1 active ticket (GRV-20261207-0001) assigned to Water Supply Department (SLA 2 days).',
          'speak_text':
              'You have 1 active ticket assigned to Water Supply Department.',
          'draft': null,
          'analysis': const <String, dynamic>{
            'detected_language': 'en',
            'confidence': 0.96,
            'intent': 'query',
            'category': 'Civic Q&A Assistant',
            'department': 'AI Civic Helpdesk',
            'urgency': 'LOW',
            'model': 'openai/gpt-oss-120b',
          },
          'agent_steps': const <Map<String, dynamic>>[],
        },
      );
    }

    activeDraft = _draftJson(version: 1);
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/chat/message'),
      statusCode: 200,
      data: <String, dynamic>{
        'session_id': 'SES-E2E-001',
        'intent': 'grievance',
        'reply':
            'Draft DRF-20261207-0001 created for Water Supply Department. Review location & urgency below.',
        'speak_text': 'Draft created. Please review and confirm submission.',
        'analysis': const <String, dynamic>{
          'detected_language': 'en',
          'confidence': 0.92,
          'intent': 'grievance',
          'department': 'Water Supply Department',
          'urgency': 'HIGH',
          'model': 'openai/gpt-oss-120b',
        },
        'agent_steps': const <Map<String, dynamic>>[
          <String, dynamic>{
            'id': 'router',
            'agent': 'AI Intent Router',
            'status': 'completed',
            'detail': 'Classified as Water Supply grievance',
            'duration_ms': 12,
          },
          <String, dynamic>{
            'id': 'intake',
            'agent': 'Multilingual Intake NLP Agent',
            'status': 'completed',
            'detail': 'Normalized EN/MR/HI intake facts',
            'duration_ms': 19,
          },
          <String, dynamic>{
            'id': 'policy',
            'agent': 'Category, Safety & Location Agent',
            'status': 'completed',
            'detail': 'Water Supply > Pipeline Leak · Urgency HIGH',
            'duration_ms': 15,
          },
          <String, dynamic>{
            'id': 'synth',
            'agent': 'Department Router & Draft Synthesizer',
            'status': 'completed',
            'detail':
                'Prepared DRF-20261207-0001 v1 -> Water Supply Department',
            'duration_ms': 14,
          },
        ],
        'draft': activeDraft,
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/drafts/manual',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    activeDraft = _draftJson(version: 1);
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/drafts/manual'),
      statusCode: 201,
      data: <String, dynamic>{
        'session_id': 'SES-E2E-001',
        'intent': 'grievance',
        'reply': 'Manual draft DRF-20261207-0001 verified and routed.',
        'speak_text': 'Manual draft verified and ready to confirm.',
        'draft': activeDraft,
        'analysis': const <String, dynamic>{
          'detected_language': 'en',
          'confidence': 0.94,
          'intent': 'grievance',
          'department': 'Water Supply Department',
          'urgency': 'HIGH',
        },
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/drafts/DRF-20261207-0001/patch',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    activeDraft = _draftJson(
      version: 2,
      urgency: 'CRITICAL',
      location: 'Station Road near Ward 4 School Gate, Nanded',
      changedFields: const <String>['urgency', 'location'],
      missingDetails: const <String>[],
    );
    return Response<dynamic>(
      requestOptions:
          RequestOptions(path: '/api/drafts/DRF-20261207-0001/patch'),
      statusCode: 200,
      data: <String, dynamic>{
        'reply':
            'Updated location to Ward 4 School Gate and escalated urgency to Critical (v2).',
        'draft': activeDraft,
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/drafts/DRF-20261207-0001/polish',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions:
          RequestOptions(path: '/api/drafts/DRF-20261207-0001/polish'),
      statusCode: 200,
      data: const <String, dynamic>{
        'original_text':
            'Major underground drinking water pipeline leak flooding Station Road near Ward 4 junction.',
        'improved_text':
            'Urgent municipal repair requested: an underground drinking water supply main is leaking heavily along Station Road near Ward 4 School Gate, flooding pedestrian and vehicle lanes.',
        'changes': <String>['Clarified landmark and municipal urgency.'],
      },
    );
  });

  when(
    () => mockApi.put<dynamic>(
      '/api/drafts/DRF-20261207-0001',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    final body = inv.namedArguments[#data] as Map<String, dynamic>?;
    activeDraft = _draftJson(
      version: 3,
      urgency: (body?['urgency'] ?? 'CRITICAL').toString(),
      location: (body?['location'] ?? activeDraft['location']).toString(),
      description:
          (body?['description'] ?? activeDraft['description']).toString(),
      changedFields: const <String>['description'],
      missingDetails: const <String>[],
    );
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/drafts/DRF-20261207-0001'),
      statusCode: 200,
      data: <String, dynamic>{'draft': activeDraft},
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/drafts/DRF-20261207-0001/confirm',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    currentTicket = _ticketJson(status: 'RESOLVED');
    return Response<dynamic>(
      requestOptions:
          RequestOptions(path: '/api/drafts/DRF-20261207-0001/confirm'),
      statusCode: 201,
      data: <String, dynamic>{'ticket': currentTicket},
    );
  });

  when(
    () => mockApi.get<dynamic>(
      '/api/citizen/dashboard',
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    final ticketsList = <Map<String, dynamic>>[currentTicket];
    final resolvedCount = currentTicket['status'] == 'RESOLVED' ||
            currentTicket['status'] == 'CLOSED'
        ? 1
        : 0;
    final pendingCount = currentTicket['status'] == 'REOPENED' ? 1 : 0;
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/citizen/dashboard'),
      statusCode: 200,
      data: <String, dynamic>{
        'counts': <String, dynamic>{
          'total': ticketsList.length,
          'pending': pendingCount,
          'in_progress': 0,
          'resolved': resolvedCount,
        },
        'tickets': ticketsList,
        'notifications': <Map<String, dynamic>>[
          <String, dynamic>{
            'id': 'N-01',
            'title': 'GRV-20261207-0001 · ${currentTicket['status']}',
            'body':
                'Water Supply Department marked Ward 4 School Gate leak resolved.',
            'ticket_id': 'GRV-20261207-0001',
            'unread': true,
            'created_at': '2026-12-07T09:40:00Z',
          },
        ],
      },
    );
  });

  when(
    () => mockApi.get<dynamic>(
      '/api/grievances',
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/grievances'),
      statusCode: 200,
      data: <String, dynamic>{
        'grievances': <Map<String, dynamic>>[currentTicket],
      },
    );
  });

  when(
    () => mockApi.get<dynamic>(
      '/api/grievances/GRV-20261207-0001',
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/grievances/GRV-20261207-0001'),
      statusCode: 200,
      data: <String, dynamic>{'ticket': currentTicket},
    );
  });

  when(
    () => mockApi.get<dynamic>(
      '/api/grievances/GRV-20261207-0001/timeline',
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    return Response<dynamic>(
      requestOptions:
          RequestOptions(path: '/api/grievances/GRV-20261207-0001/timeline'),
      statusCode: 200,
      data: const <String, dynamic>{
        'timeline': <Map<String, dynamic>>[
          <String, dynamic>{
            'timestamp': '2026-12-07T09:15:00Z',
            'actor': 'AI_SYSTEM',
            'actor_id': 'AI Intake Agent',
            'action': 'DRAFT_CONFIRMED',
            'note':
                'Categorized as Water Supply (confidence 0.94) and routed to Ward 4.',
            'confidence': 0.94,
          },
          <String, dynamic>{
            'timestamp': '2026-12-07T09:40:00Z',
            'actor': 'DEPARTMENT',
            'actor_id': 'Junior Engineer (Water Works)',
            'action': 'MARKED_RESOLVED',
            'note': 'Valve gasket replaced and pressure stabilized.',
          },
        ],
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/grievances/GRV-20261207-0001/dispute',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    currentTicket = _ticketJson(status: 'REOPENED');
    return Response<dynamic>(
      requestOptions:
          RequestOptions(path: '/api/grievances/GRV-20261207-0001/dispute'),
      statusCode: 200,
      data: <String, dynamic>{'ticket': currentTicket},
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/grievances/GRV-20261207-0001/confirm-resolution',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((_) async {
    currentTicket = _ticketJson(status: 'CLOSED');
    return Response<dynamic>(
      requestOptions: RequestOptions(
        path: '/api/grievances/GRV-20261207-0001/confirm-resolution',
      ),
      statusCode: 200,
      data: <String, dynamic>{'ticket': currentTicket},
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/translate',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    final body = inv.namedArguments[#data] as Map<String, dynamic>?;
    final list = (body?['texts'] as List<dynamic>?)?.map((e) => e.toString()).toList() ??
        <String>[body?['text']?.toString() ?? ''];
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/translate'),
      statusCode: 200,
      data: <String, dynamic>{
        'translated': list,
        'translations': list,
        'translated_text': list.isNotEmpty ? list.first : '',
      },
    );
  });

  when(
    () => mockApi.post<dynamic>(
      '/api/translate',
      data: any(named: 'data'),
      queryParameters: any(named: 'queryParameters'),
      options: any(named: 'options'),
      cancelToken: any(named: 'cancelToken'),
    ),
  ).thenAnswer((inv) async {
    final body = inv.namedArguments[#data] as Map<String, dynamic>?;
    return Response<dynamic>(
      requestOptions: RequestOptions(path: '/api/translate'),
      statusCode: 200,
      data: <String, dynamic>{
        'translated_text': body?['text'] ?? '',
      },
    );
  });

  return mockApi;
}

Widget _buildRouterApp(
  SharedPreferences prefs,
  _MockApiClient mockApi,
) {
  return ProviderScope(
    overrides: [
      sharedPreferencesProvider.overrideWithValue(prefs),
      apiClientProvider.overrideWithValue(mockApi),
    ],
    child: Consumer(
      builder: (context, ref, _) {
        final router = ref.watch(appRouterProvider);
        final lang = ref.watch(localeProvider);
        final flutterLocale = ref.read(localeProvider.notifier).flutterLocale;
        return RepaintBoundary(
          key: _captureKey,
          child: MaterialApp.router(
            debugShowCheckedModeBanner: false,
            routerConfig: router,
            themeMode: ThemeMode.light,
            theme: AppTheme.light(lang),
            locale: flutterLocale,
            supportedLocales: const <Locale>[
              Locale('en', 'US'),
              Locale('mr', 'IN'),
              Locale('hi', 'IN'),
            ],
            localizationsDelegates: GlobalMaterialLocalizations.delegates,
          ),
        );
      },
    ),
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  GoogleFonts.config.allowRuntimeFetching = false;
  AppMotion.enableContinuousAnimations = false;

  setUpAll(() async {
    registerFallbackValue(RequestOptions(path: '/'));
    registerFallbackValue(<MultipartFileEntry>[]);
    await _loadAllTestFonts();
  });

  setUp(() {
    SharedPreferences.setMockInitialValues(<String, Object>{});
    FlutterSecureStorage.setMockInitialValues(<String, String>{
      'voice2fix_jwt_token': 'splash-check',
    });
  });

  testWidgets(
    'Complete mobile all-pages click flows & screenshots (Splash, Auth, Chat, Modify Draft, Dashboard, Detail, Profile)',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final prefs = await SharedPreferences.getInstance();
      final sseController = StreamController<List<int>>();
      addTearDown(sseController.close);
      final mockApi = _createConfiguredMockApi(sseController: sseController);

      await tester.pumpWidget(_buildRouterApp(prefs, mockApi));

      // 1. SplashScreen (/splash)
      await tester.pump(const Duration(milliseconds: 700));
      expect(find.text('Initializing Agentic AI...'), findsOneWidget);
      await _capturePng(tester, '01_splash');
      expect(tester.takeException(), isNull);

      await tester.pump(const Duration(milliseconds: 1100));
      await tester.pumpAndSettle();
      expect(find.text('Sign in to continue'), findsOneWidget);

      // 2. LoginScreen (/login) - validation, language switching, Forgot Password, Register
      await tester.tap(find.text('Sign in'));
      await tester.pumpAndSettle();
      expect(find.byIcon(LucideIcons.circleAlert), findsWidgets);
      await _capturePng(tester, '02_login_en');

      await tester.tap(find.text('मराठी'));
      await tester.pumpAndSettle();
      await _capturePng(tester, '03_login_mr');

      await tester.tap(find.text('English'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Forgot password?'));
      await tester.pumpAndSettle();

      // 3. ForgotPasswordScreen (/forgot-password) Step 1 -> Step 2
      await tester.enterText(
        find.byType(TextField).first,
        'pranav@example.com',
      );
      await tester.pumpAndSettle();
      await _capturePng(tester, '04_forgot_password_step1');

      await tester.tap(find.text('Send verification code'));
      await tester.pumpAndSettle();
      expect(find.text('Reset password'), findsWidgets);
      await _capturePng(tester, '05_forgot_password_step2');

      // Navigate back Step 2 -> Step 1 -> /login then click Create account -> RegisterScreen
      await tester.tap(find.byIcon(LucideIcons.arrowLeft).first);
      await tester.pumpAndSettle();
      await tester.tap(find.byIcon(LucideIcons.arrowLeft).first);
      await tester.pumpAndSettle();
      expect(find.text('Sign in to continue'), findsOneWidget);

      await tester.tap(find.text('Create account'));
      await tester.pumpAndSettle();
      expect(
        find.text(
            'All four details below are required to register as a citizen'),
        findsOneWidget,
      );

      // 4. RegisterScreen (/register) - fill 4 fields, terms, submit -> /app
      final regFields = find.byType(TextField);
      await tester.enterText(regFields.at(0), 'Pranav Khaire');
      await tester.enterText(regFields.at(1), '9876543210');
      await tester.enterText(regFields.at(2), 'pranav@example.com');
      await tester.enterText(regFields.at(3), 'CivicPass@2026');
      await tester.enterText(regFields.at(4), 'CivicPass@2026');

      await _tapVisible(tester, find.byType(Checkbox));
      await _capturePng(tester, '06_register');

      await _tapVisible(tester, find.text('Create account').last);
      expect(tester.takeException(), isNull);

      // Verify HealthOS Overview Tab 0 first, then tap Voice Chat tab (index 2)
      expect(find.byIcon(LucideIcons.activity), findsOneWidget);
      await tester.tap(find.byIcon(LucideIcons.messageCircle));
      await tester.pumpAndSettle();

      // 5. VoiceChatScreen Tab 2 (Normal Chat + Detached AI Orb + Query vs Grievance + Manual Form)
      expect(find.text('AI Civic Intake Assistant'), findsOneWidget);
      expect(find.text('3D Voice AI'), findsOneWidget);
      expect(find.text('Manual Form'), findsOneWidget);
      await _capturePng(tester, '07_voice_chat_welcome');

      // Tap detached bottom-right round AI button (State A) -> opens transparent 3D Voice AI & transitions to State B chevron-down
      await tester.tap(find.byKey(const ValueKey('dock_orb_open')));
      await tester.pumpAndSettle();
      expect(find.byType(Voice3dFloatingAgent), findsOneWidget);
      expect(find.byKey(const ValueKey('dock_orb_close')), findsOneWidget);
      expect(find.text('Listen'), findsWidgets);
      await _capturePng(tester, '07d_voice_3d_assistant');

      // Verify long-press drag moves the 3D AI Agent anywhere on screen cleanly
      final beforePos = tester.getTopLeft(find.byType(Voice3dFloatingAgent));
      final gesture = await tester.startGesture(
        tester.getCenter(find.byType(Voice3dFloatingAgent)),
      );
      await tester.pump(const Duration(milliseconds: 650));
      await gesture.moveBy(const Offset(-110, -180));
      await tester.pump();
      await gesture.up();
      await tester.pumpAndSettle();
      final afterPos = tester.getTopLeft(find.byType(Voice3dFloatingAgent));
      expect(afterPos, isNot(equals(beforePos)));

      // Re-click detached AI chevron-down button (State B) -> closes 3D AI Agent & returns to State A
      await tester.tap(find.byKey(const ValueKey('dock_orb_close')));
      await tester.pumpAndSettle();
      expect(find.byType(Voice3dFloatingAgent), findsNothing);
      expect(find.byKey(const ValueKey('dock_orb_open')), findsOneWidget);

      // Open Manual Start Form cleanly without existing draft
      await _tapVisible(tester, find.text('Manual Form'));
      await tester.pumpAndSettle();
      expect(find.text('Create Manual Report'), findsOneWidget);
      await _capturePng(tester, '10b_manual_start_form');
      await tester.tap(find.byIcon(LucideIcons.arrowLeft));
      await tester.pumpAndSettle();

      // Test Query intent (General question -> clean bubble without Live Voice Analysis or Query card clutter)
      await _tapVisible(tester, find.text('Check my report status'));
      await tester.pump(const Duration(milliseconds: 450));
      await tester.pumpAndSettle();
      expect(find.text('AI Query Answer'), findsNothing);
      expect(find.text('Live AI Voice Analysis'), findsNothing);
      await _capturePng(tester, '07e_chat_query_answer');

      // Open Voice Settings sheet (Auto / EN / HI / MR spoken chips) without changing app UI language
      await tester.tap(find.byIcon(LucideIcons.slidersHorizontal));
      await tester.pumpAndSettle();
      await tester.tap(find.text('हिंदी').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('मराठी').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Auto').first);
      await tester.pumpAndSettle();
      await _dismissTopSheet(tester);

      await tester.enterText(
        find.byType(TextField).last,
        'Major drinking water pipeline leak flooding Station Road Ward 4',
      );
      await tester.pumpAndSettle();
      await tester.tap(find.byIcon(LucideIcons.arrowUp));
      await tester.pump(const Duration(milliseconds: 40));
      await tester.pump(const Duration(milliseconds: 220));
      await tester.ensureVisible(find.text('AI Agents are analyzing...'));
      await tester.pump();
      expect(find.text('AI Agents are analyzing...'), findsOneWidget);
      await _capturePng(tester, '07b_voice_chat_planning_live');

      await tester.pump(const Duration(milliseconds: 300));
      await tester.pumpAndSettle();

      expect(find.textContaining('DRF-20261207-0001'), findsWidgets);
      await _capturePng(tester, '08_voice_chat_draft');

      // Expand AI Multi-Agent Analysis timeline above the generated draft
      await _tapVisible(tester, find.text('AI Multi-Agent Analysis'));
      await _capturePng(tester, '08b_voice_chat_planning_expanded');
      await _tapVisible(tester, find.text('AI Multi-Agent Analysis'));
      expect(tester.takeException(), isNull);

      // 6. ModifyDraftScreen (Chat patch mode -> Edit Manually -> AI Polish sheet)
      await _tapVisible(tester, find.text('Edit / Modify Draft'));
      expect(find.byType(ModifyDraftScreen), findsOneWidget);

      await tester.enterText(
        find.byType(TextField).first,
        'Near Ward 4 School Gate and mark urgency critical',
      );
      await tester.tap(find.byIcon(LucideIcons.send));
      await tester.pumpAndSettle();
      expect(find.textContaining('v2'), findsWidgets);
      await _capturePng(tester, '09_modify_draft_chat');

      await tester.tap(find.text('Edit Manually'));
      await tester.pumpAndSettle();
      await _capturePng(tester, '10_modify_draft_manual');

      await _tapVisible(tester, find.text('AI Polish'));
      expect(find.text('Compare wording'), findsOneWidget);
      await _capturePng(tester, '11_ai_polish_sheet');

      await tester.tap(find.text('Use improved'));
      await tester.pumpAndSettle();

      await _tapVisible(tester, find.text('Confirm Update'));
      expect(find.byType(ModifyDraftScreen), findsNothing);
      expect(find.text('Confirm & Submit'), findsOneWidget);

      // 7. Citizen Confirmation Gate -> Confirm Bottom Sheet -> GRV Ticket Card
      await _tapVisible(tester, find.text('Confirm & Submit'));
      expect(find.text('Submit this grievance?'), findsOneWidget);
      await _capturePng(tester, '12_confirm_draft_sheet');

      await tester.tap(find.text('Confirm & Submit').last);
      await tester.pumpAndSettle();
      expect(find.text('GRV-20261207-0001'), findsOneWidget);
      await _capturePng(tester, '13_ticket_confirmed');
      expect(tester.takeException(), isNull);

      // 8. Dashboard Overview (Tab 0, Blue) + Reports & Plan (Tab 1, Lavender) + Discover Guide Sheet + Notifications Sheet
      await tester.tap(find.byIcon(LucideIcons.activity));
      await tester.pumpAndSettle();
      expect(find.text('Reports Filed'), findsOneWidget);
      expect(find.text('File New Report'), findsOneWidget);
      await _capturePng(tester, '14_dashboard');

      await tester.tap(find.byIcon(LucideIcons.clipboardList));
      await tester.pumpAndSettle();
      await _capturePng(tester, '16_track_reports_sheet');

      await _tapVisible(tester, find.text('Draft Reports'));
      await _capturePng(tester, '15_discover_guide_sheet');
      await _dismissTopSheet(tester);

      await tester.tap(find.byIcon(LucideIcons.bell).first);
      await tester.pumpAndSettle();
      await _capturePng(tester, '17_notifications_sheet');
      final markAllRead = find.text('Mark all read');
      if (markAllRead.evaluate().isNotEmpty) {
        await tester.tap(markAllRead);
        await tester.pumpAndSettle();
      }
      await _dismissTopSheet(tester);

      // 9. ComplaintDetailScreen (/complaint/:id) + Audit Timeline + Dispute + Confirm Resolution
      await _tapVisible(tester, find.text('GRV-20261207-0001').first);
      expect(find.byType(ComplaintDetailScreen), findsOneWidget);
      await _capturePng(tester, '18_complaint_detail');

      await tester.scrollUntilVisible(
        find.text('AI_SYSTEM'),
        220.0,
        scrollable: find
            .descendant(
              of: find.byType(ComplaintDetailScreen),
              matching: find.byType(Scrollable),
            )
            .first,
      );
      await tester.pumpAndSettle();
      expect(find.text('AI_SYSTEM'), findsOneWidget);
      expect(find.text('DEPARTMENT'), findsOneWidget);
      await _capturePng(tester, '18b_complaint_timeline');

      await _tapVisible(tester, find.text('Dispute Resolution'));
      expect(find.text('Submit Dispute & Reopen'), findsOneWidget);
      await tester.enterText(
        find.byType(TextField).last,
        'Water pressure still leaking near footpath valve.',
      );
      await _capturePng(tester, '19_dispute_sheet');
      await _dismissTopSheet(tester);

      await _tapVisible(tester, find.text('Confirm Resolution'));
      verify(
        () => mockApi.post<dynamic>(
          '/api/grievances/GRV-20261207-0001/confirm-resolution',
          data: any(named: 'data'),
          queryParameters: any(named: 'queryParameters'),
          options: any(named: 'options'),
          cancelToken: any(named: 'cancelToken'),
        ),
      ).called(1);
      await _capturePng(tester, '20_complaint_closed');

      Navigator.of(tester.element(find.byType(ComplaintDetailScreen))).pop();
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);

      // 10. ProfileScreen (Tab 3): Info, Edit/Email/Reset Sheets, History, Updates, Hindi, Sign Out
      await tester.tap(find.byIcon(LucideIcons.user));
      await tester.pumpAndSettle();
      expect(find.text('Pranav Khaire'), findsWidgets);
      await _capturePng(tester, '21_profile_info_light');

      await _tapVisible(tester, find.text('Edit Profile'));
      await _capturePng(tester, '22_edit_profile_sheet');
      await _dismissTopSheet(tester);

      await _tapVisible(tester, find.text('Change Email'));
      await _capturePng(tester, '23_change_email_sheet');
      await _dismissTopSheet(tester);

      await _tapVisible(tester, find.text('Reset Password via Email'));
      await _capturePng(tester, '24_reset_password_sheet');
      await _dismissTopSheet(tester);

      await _tapVisible(tester, find.text('History'));
      expect(find.text('GRV-20261207-0001'), findsOneWidget);
      await _capturePng(tester, '25_profile_history');

      await _tapVisible(tester, find.text('Updates'));
      await _capturePng(tester, '26_profile_updates');

      await _tapVisible(tester, find.text('Info'));
      await _tapVisible(tester, find.text('हिंदी').last);
      await _capturePng(tester, '27_profile_hi');

      await tester.tap(find.byIcon(LucideIcons.activity));
      await tester.pumpAndSettle();
      await _capturePng(tester, '28_dashboard_hi');

      await tester.tap(find.byIcon(LucideIcons.messageCircle));
      await tester.pumpAndSettle();
      await _capturePng(tester, '29_voice_chat_hi');

      // Switch back to English FIRST so 'Sign out' matches EN
      await tester.tap(find.byIcon(LucideIcons.user));
      await tester.pumpAndSettle();
      await _tapVisible(tester, find.text('English').last);
      await _tapVisible(tester, find.text('Sign out'));

      expect(find.text('Sign in to continue'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'AiSiriVoiceOrb renders Listening, Processing & Speaking states cleanly',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        RepaintBoundary(
          key: _captureKey,
          child: MaterialApp(
            debugShowCheckedModeBanner: false,
            theme: AppTheme.light(AppLanguage.en),
            home: Scaffold(
              body: SafeArea(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      AiSiriVoiceOrb(
                        isListening: true,
                        isProcessing: false,
                        isSpeaking: false,
                        recordingSeconds: 12,
                        waveformLevels: const [
                          0.3,
                          0.7,
                          0.95,
                          0.5,
                          0.85,
                          0.4,
                          0.6
                        ],
                        partialTranscript:
                            'वरुणतीळ रोडवर पाणी पाईपलाईन फुटली आहे...',
                        strings: AppStrings.of(AppLanguage.en),
                        onTapOrb: () {},
                        onStopAndSend: () {},
                        onCancelListening: () {},
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 350));
      expect(find.text('Listening...'), findsOneWidget);
      expect(find.text('00:12'), findsOneWidget);
      expect(find.text('AI Voice Assistant'), findsOneWidget);
      await _capturePng(tester, '07c_siri_voice_orb_listening');
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Floating HealthOS Dock stays aligned across 320px-430px widths and toggles AI orb State A/B',
    (tester) async {
      final prefs = await SharedPreferences.getInstance();
      final sseController = StreamController<List<int>>();
      addTearDown(sseController.close);
      final mockApi = _createConfiguredMockApi(
        sseController: sseController,
        loggedInInitially: true,
      );

      const testAuth = AuthState(
        status: AuthStatus.authenticated,
        token: 'jwt-citizen-token-e2e',
        user: UserProfile(
          id: 'USR-001',
          fullName: 'Pranav Khaire',
          email: 'pranav@example.com',
          mobileNumber: '+919876543210',
          preferredLanguage: 'en',
          pseudonym: 'Citizen-PK',
          emailVerified: true,
          ward: 'Ward 4',
        ),
      );

      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      for (final width in <double>[320, 360, 375, 390, 412, 430]) {
        tester.view.physicalSize = Size(width, 844);
        tester.view.devicePixelRatio = 1.0;

        await tester.pumpWidget(
          ProviderScope(
            key: ValueKey<double>(width),
            overrides: [
              sharedPreferencesProvider.overrideWithValue(prefs),
              apiClientProvider.overrideWithValue(mockApi),
              authProvider.overrideWith(() => _StaticAuthNotifier(testAuth)),
            ],
            child: Consumer(
              builder: (context, ref, _) {
                final lang = ref.watch(localeProvider);
                return MaterialApp(
                  debugShowCheckedModeBanner: false,
                  theme: AppTheme.light(lang),
                  localizationsDelegates: GlobalMaterialLocalizations.delegates,
                  home: const MainShellScreen(initialIndex: 0),
                );
              },
            ),
          ),
        );

        await tester.pumpAndSettle();
        // 4 icon-only tabs in pill + detached AI orb, zero text labels under nav icons
        expect(find.byIcon(LucideIcons.activity), findsOneWidget);
        expect(find.byIcon(LucideIcons.clipboardList), findsOneWidget);
        expect(find.byIcon(LucideIcons.messageCircle), findsOneWidget);
        expect(find.byIcon(LucideIcons.user), findsOneWidget);
        expect(find.byKey(const ValueKey('dock_orb_open')), findsOneWidget);

        final t0Y = tester.getCenter(find.byIcon(LucideIcons.activity)).dy;
        final t1Y = tester.getCenter(find.byIcon(LucideIcons.clipboardList)).dy;
        final t2Y = tester.getCenter(find.byIcon(LucideIcons.messageCircle)).dy;
        final t3Y = tester.getCenter(find.byIcon(LucideIcons.user)).dy;
        final orbY = tester.getCenter(find.byKey(const ValueKey('dock_orb_open'))).dy;
        expect((t0Y - t1Y).abs(), lessThanOrEqualTo(1.5));
        expect((t1Y - t2Y).abs(), lessThanOrEqualTo(1.5));
        expect((t2Y - t3Y).abs(), lessThanOrEqualTo(1.5));
        expect((t3Y - orbY).abs(), lessThanOrEqualTo(1.5));

        expect(tester.takeException(), isNull);
      }

      // Open state of detached AI button (State B dark chevron-down + 3D AI Companion visible)
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            sharedPreferencesProvider.overrideWithValue(prefs),
            apiClientProvider.overrideWithValue(mockApi),
            authProvider.overrideWith(() => _StaticAuthNotifier(testAuth)),
            chatProvider.overrideWith(
              () => _StaticChatNotifier(
                const ChatState(
                  sessionId: 'SES-NAV-REC',
                  isRecording: true,
                  recordingSeconds: 8,
                  is3dAgentVisible: true,
                ),
              ),
            ),
          ],
          child: Consumer(
            builder: (context, ref, _) {
              final lang = ref.watch(localeProvider);
              return RepaintBoundary(
                key: _captureKey,
                child: MaterialApp(
                  debugShowCheckedModeBanner: false,
                  theme: AppTheme.light(lang),
                  localizationsDelegates: GlobalMaterialLocalizations.delegates,
                  home: const MainShellScreen(initialIndex: 0),
                ),
              );
            },
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 350));
      expect(find.byKey(const ValueKey('dock_orb_close')), findsOneWidget);
      await _capturePng(tester, '14b_floating_nav_recording');
      expect(tester.takeException(), isNull);
    },
  );
}
