import 'dart:math';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../core/network/api_client.dart';
import '../../core/i18n/app_strings.dart';
import '../../core/i18n/locale_provider.dart';
import 'chat_models.dart';
import 'draft_card_widget.dart';

String classificationTitle(AppLanguage lang) => switch (lang) {
      AppLanguage.mr => 'तक्रार तपासा',
      AppLanguage.hi => 'शिकायत जाँचें',
      _ => 'Check report',
    };

class ClassificationScreen extends ConsumerStatefulWidget {
  const ClassificationScreen({super.key, required this.initial});
  final String initial;
  @override
  ConsumerState<ClassificationScreen> createState() => _ClassificationState();
}

String _key() => List.generate(16,
        (_) => Random.secure().nextInt(256).toRadixString(16).padLeft(2, '0'))
    .join();
typedef _Issue = Map<String, dynamic>;

class _ClassificationState extends ConsumerState<ClassificationScreen> {
  final conversation = _key();
  late final input = TextEditingController(text: widget.initial);
  final items = <_Issue>[];
  final replies = <String, TextEditingController>{};
  final keys = <String, String>{};
  bool busy = false;
  bool failed = false;
  int? errorCode;

  @override
  void dispose() {
    input.dispose();
    for (final c in replies.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> refreshIssue(String id) async {
    if (busy) return;
    setState(() {
      busy = true;
      failed = false;
    });
    try {
      final response = await ref
          .read(apiClientProvider)
          .get<_Issue>('/api/v1/grievance-intake/$id');
      if (!mounted) return;
      final index = items.indexWhere((row) => row['issue_id'] == id);
      if (index >= 0 && response.data != null) items[index] = response.data!;
    } on ApiException catch (err) {
      errorCode = err.statusCode;
      failed = true;
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> send({_Issue? issue, bool confirm = false}) async {
    final id = issue?['issue_id'] as String?;
    final text = id == null ? input.text : replies[id]?.text ?? '';
    if (busy || (!confirm && text.trim().isEmpty)) return;
    setState(() {
      busy = true;
      failed = false;
    });
    final action = id == null
        ? 'classify'
        : confirm
            ? '$id/confirm'
            : '$id/clarify';
    final request = '$action/$text';
    try {
      final res = await ref
          .read(apiClientProvider)
          .post<_Issue>('/api/v1/grievance-intake/$action',
              options: Options(receiveTimeout: const Duration(minutes: 3)),
              data: confirm
                  ? {'revision': issue!['revision']}
                  : {
                      'query': text,
                      'conversation_id': conversation,
                      'idempotency_key': keys.putIfAbsent(request, _key)
                    });
      if (!mounted) return;
      final updates =
          confirm ? [res.data!] : (res.data!['issues'] as List).cast<_Issue>();
      for (final row in updates) {
        final i = items.indexWhere((x) => x['issue_id'] == row['issue_id']);
        if (i < 0) {
          items.add(row);
        } else {
          items[i] = row;
        }
      }
      replies[id]?.clear();
      keys.remove(request);
    } on ApiException catch (err) {
      errorCode = err.statusCode;
      failed = true;
    } catch (_) {
      errorCode = null;
      failed = true;
    } finally {
      if (mounted) {
        setState(() {
          busy = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final lang = ref.watch(localeProvider);
    final strings = ref.watch(stringsProvider);
    String t(String en, String mr, String hi) =>
        switch (lang) { AppLanguage.mr => mr, AppLanguage.hi => hi, _ => en };
    final title = classificationTitle(lang);
    return Scaffold(
        appBar: AppBar(title: Text(title)),
        body: SafeArea(
            child: ListView(padding: const EdgeInsets.all(16), children: [
          if (items.isEmpty) ...[
            TextField(
                controller: input,
                enabled: !busy,
                minLines: 4,
                maxLines: 10,
                maxLength: 1500,
                decoration: InputDecoration(
                    labelText:
                        t('Describe the issue', 'समस्या लिहा', 'समस्या लिखें'),
                    border: const OutlineInputBorder())),
            FilledButton(onPressed: busy ? null : send, child: Text(title)),
          ],
          if (busy) ...[
            const LinearProgressIndicator(),
            Text(t('Checking your report…', 'तक्रार तपासत आहोत…',
                'शिकायत जाँच रहे हैं…'))
          ],
          if (failed)
            Text(
                switch (errorCode) {
                  503 => t(
                      'Report checking is not available yet. Use manual reporting.',
                      'तपासणी सध्या उपलब्ध नाही. तक्रार स्वतः नोंदवा.',
                      'जाँच अभी उपलब्ध नहीं है। शिकायत मैन्युअल रूप से दर्ज करें।'),
                  401 => t('Sign in again to continue.',
                      'कृपया पुन्हा लॉग इन करा.', 'कृपया फिर से लॉग इन करें।'),
                  409 => t(
                      'This report changed. Check it again.',
                      'तक्रार बदलली आहे. पुन्हा तपासा.',
                      'शिकायत बदल गई है। फिर जाँचें।'),
                  429 => t('Try again in a minute.',
                      'एका मिनिटाने प्रयत्न करा.', 'एक मिनट बाद कोशिश करें।'),
                  _ => t(
                      'Request failed. Check your connection and try again.',
                      'विनंती अयशस्वी झाली. कनेक्शन तपासून पुन्हा प्रयत्न करा.',
                      'अनुरोध विफल हुआ। कनेक्शन जाँचकर फिर कोशिश करें।')
                },
                style: TextStyle(color: Theme.of(context).colorScheme.error)),
          for (final item in items)
            Builder(builder: (context) {
              final status = item['status'];
              final canConfirm = status == 'AWAITING_CONFIRMATION';
              final reply = replies.putIfAbsent(
                  item['issue_id'] as String, TextEditingController.new);
              return Card(
                  child: Padding(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          spacing: 12,
                          children: [
                            ExpansionTile(
                                tilePadding: EdgeInsets.zero,
                                title:
                                    Text(t('Original', 'मूळ मजकूर', 'मूल पाठ')),
                                children: [
                                  SelectableText(
                                      item['original_query'] as String)
                                ]),
                            Text(
                                t('Review the wording', 'मजकूर तपासा',
                                    'विवरण जाँचें'),
                                style: Theme.of(context).textTheme.titleMedium),
                            SelectableText(item['cleaned_query'] as String),
                            if (item['category'] != null)
                              DraftRoutingDetails(
                                draft: GrievanceDraft.fromJson(item),
                                strings: strings,
                              ),
                            if (canConfirm ||
                                status == 'NEEDS_CLARIFICATION') ...[
                              if (item['question'] != null)
                                Text(item['question'] as String),
                              TextField(
                                  controller: reply,
                                  enabled: !busy,
                                  maxLength: 1500,
                                  maxLines: 3,
                                  decoration: InputDecoration(
                                      labelText: t(
                                          'Add a correction or detail',
                                          'दुरुस्ती किंवा तपशील लिहा',
                                          'सुधार या जानकारी जोड़ें'),
                                      border: const OutlineInputBorder())),
                              OutlinedButton(
                                  onPressed:
                                      busy ? null : () => send(issue: item),
                                  child: Text(t('Check again', 'पुन्हा तपासा',
                                      'फिर जाँचें'))),
                              if (canConfirm)
                                ValueListenableBuilder(
                                    valueListenable: reply,
                                    builder: (context, value, _) =>
                                        FilledButton(
                                            onPressed: busy ||
                                                    value.text.trim().isNotEmpty
                                                ? null
                                                : () => send(
                                                    issue: item, confirm: true),
                                            child: Text(t(
                                                'Confirm wording',
                                                'मजकूर मान्य करा',
                                                'विवरण की पुष्टि करें')))),
                            ] else
                              Text(switch (status) {
                                'SHADOW_CONFIRMED' => t(
                                    'Wording confirmed. No ticket was sent.',
                                    'मजकूर मान्य केला. तक्रार पाठवली नाही.',
                                    'विवरण की पुष्टि हुई। शिकायत नहीं भेजी गई।'),
                                'NON_GRIEVANCE' => t(
                                    'Use chat for questions and updates.',
                                    'प्रश्नांसाठी चॅट वापरा.',
                                    'प्रश्नों के लिए चैट का उपयोग करें।'),
                                'TICKET_CREATED' => item['ticket_id'] as String,
                                'HUMAN_REVIEW' || 'PROTECTED_REVIEW' => t(
                                    'Waiting for staff review',
                                    'कर्मचारी तपासणी प्रलंबित',
                                    'कर्मचारी समीक्षा लंबित'),
                                _ => status.toString().replaceAll('_', ' '),
                              }),
                            if (status != 'TICKET_CREATED' &&
                                status != 'SHADOW_CONFIRMED')
                              TextButton.icon(
                                onPressed: busy
                                    ? null
                                    : () => refreshIssue(
                                        item['issue_id'] as String),
                                icon: const Icon(Icons.refresh),
                                label: Text(t('Refresh status', 'स्थिती तपासा',
                                    'स्थिति जाँचें')),
                              ),
                            SelectableText(item['issue_id'] as String,
                                style: Theme.of(context).textTheme.bodySmall),
                          ])));
            }),
        ])));
  }
}
