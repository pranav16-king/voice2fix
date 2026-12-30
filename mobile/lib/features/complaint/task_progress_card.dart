import 'package:flutter/material.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';

/// Citizen view of the departments working on one complaint. No officer details or notes.
class TaskProgressCard extends StatelessWidget {
  const TaskProgressCard({super.key, required this.data});

  /// Response of `GET /api/grievances/{id}/tasks` for a citizen.
  final Map<String, dynamic> data;

  static const Map<String, String> _labels = <String, String>{
    'COMPLETED': 'Completed',
    'IN_PROGRESS': 'Work in progress',
    'PENDING': 'Pending',
    'WAITING': 'Waiting for another department',
  };

  @override
  Widget build(BuildContext context) {
    final tasks = (data['tasks'] as List<dynamic>? ?? const <dynamic>[])
        .whereType<Map<String, dynamic>>()
        .toList();
    if (tasks.isEmpty) return const SizedBox.shrink();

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
            'Departments working on your complaint',
            style: context.appText.headlineSmall,
          ),
          const SizedBox(height: AppSpacing.s4),
          if (data['coordinating_department'] != null)
            TranslatedText(
              'Responsible department: ${data['coordinating_department']}',
              style: context.appText.labelLarge,
            ),
          if (data['expected_by'] != null)
            TranslatedText(
              'Expected by ${data['expected_by'].toString().split('T').first}',
              style: context.appText.bodySmall,
            ),
          LinearProgressIndicator(
            value: ((data['progress_percent'] as num?) ?? 0) / 100,
          ),
          const SizedBox(height: AppSpacing.s4),
          TranslatedText(
            '${data['completed'] ?? 0} of ${data['total'] ?? tasks.length} completed',
            style: context.appText.bodyMedium,
          ),
          const SizedBox(height: AppSpacing.s12),
          for (final task in tasks)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.s8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TranslatedText(
                    task['department']?.toString() ?? '',
                    style: context.appText.labelLarge,
                  ),
                  TranslatedText(
                    _labels[task['status']] ?? 'Pending',
                    style: context.appText.bodySmall,
                  ),
                ],
              ),
            ),
          for (final event in (data['timeline'] as List<dynamic>? ?? const <dynamic>[]))
            if (event is Map<String, dynamic>)
              TranslatedText(
                '${event['at']?.toString().split('T').first ?? ''}  ${event['text'] ?? ''}',
                style: context.appText.bodySmall,
              ),
          if (data['final_resolution'] != null)
            TranslatedText(
              'Resolution: ${data['final_resolution']}',
              style: context.appText.bodyMedium,
            ),
        ],
      ),
    );
  }
}
