import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';

/// Citizen view of who is handling a disputed or overdue complaint, and what happened so far.
class EscalationCard extends StatelessWidget {
  const EscalationCard({super.key, required this.data});

  /// Response of `GET /api/grievances/{id}/escalations`.
  final Map<String, dynamic> data;

  static const Map<String, String> _titles = <String, String>{
    'CITIZEN_DISPUTED': 'You disputed the resolution',
    'ESCALATED': 'Moved to a higher officer',
    'HUMAN_INTERVENTION_REQUIRED': 'Waiting for a senior decision',
    'HUMAN_DECISION': 'A senior officer decided',
  };

  static String _date(Object? raw) {
    final parsed = DateTime.tryParse(raw?.toString() ?? '');
    return parsed == null
        ? '—'
        : DateFormat('d MMM, h:mm a').format(parsed.toLocal());
  }

  @override
  Widget build(BuildContext context) {
    final events = (data['events'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .toList();
    if (events.isEmpty) return const SizedBox.shrink();

    return Container(
      margin: const EdgeInsets.only(bottom: AppSpacing.s16),
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: HealthOsTokens.bgSurface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: HealthOsTokens.borderHairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          TranslatedText(
            data['label']?.toString() ?? '',
            style: context.appText.headlineSmall,
          ),
          const SizedBox(height: AppSpacing.s4),
          TranslatedText(
            'Now with: ${data['level_name'] ?? '—'}',
            style: context.appText.bodyMedium,
          ),
          if (data['label'] != 'Resolved')
            TranslatedText(
              'Deadline: ${_date(data['deadline'])}',
              style: context.appText.bodyMedium,
            ),
          const SizedBox(height: AppSpacing.s12),
          for (final event in events)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.s8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TranslatedText(
                    _titles[event['event_type']] ?? 'Update',
                    style: context.appText.labelLarge,
                  ),
                  Text(
                    _date(event['created_at']),
                    style: context.appText.bodySmall,
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}
