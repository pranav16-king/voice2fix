import 'package:flutter/material.dart';

import '../../core/theme/app_tokens.dart';
import '../../core/widgets/common_widgets.dart';

/// Asks only for the details a newer rule needs, on the same complaint.
class MissingInformationCard extends StatefulWidget {
  const MissingInformationCard({
    super.key,
    required this.fields,
    required this.onSubmit,
  });

  /// `fields` from `GET /api/grievances/{id}/missing-information`.
  final List<Map<String, dynamic>> fields;

  /// Returns an error message, or null when the answers were saved.
  final Future<String?> Function(Map<String, String> answers) onSubmit;

  @override
  State<MissingInformationCard> createState() => _MissingInformationCardState();
}

class _MissingInformationCardState extends State<MissingInformationCard> {
  final Map<String, String> _answers = <String, String>{};
  bool _sending = false;
  String? _error;

  Future<void> _send() async {
    final filled = <String, String>{
      for (final entry in _answers.entries)
        if (entry.value.trim().isNotEmpty) entry.key: entry.value.trim(),
    };
    if (filled.isEmpty) {
      setState(() => _error = 'Please answer at least one question.');
      return;
    }
    setState(() {
      _sending = true;
      _error = null;
    });
    final error = await widget.onSubmit(filled);
    if (!mounted) return;
    setState(() {
      _sending = false;
      _error = error;
      if (error == null) _answers.clear();
    });
  }

  Widget _input(Map<String, dynamic> field) {
    final name = field['name'].toString();
    final label = field['question']?.toString() ?? name;
    final choices = field['type'] == 'boolean'
        ? const <String>['Yes', 'No']
        : (field['allowed_values'] as List<dynamic>? ?? const <dynamic>[])
            .map((c) => c.toString())
            .toList();
    if (choices.isNotEmpty) {
      return DropdownButtonFormField<String>(
        key: ValueKey<String>(name),
        isExpanded: true,
        decoration: InputDecoration(labelText: label),
        items: [
          for (final choice in choices)
            DropdownMenuItem<String>(value: choice, child: Text(choice)),
        ],
        onChanged: (value) => _answers[name] = value ?? '',
      );
    }
    return TextField(
      key: ValueKey<String>(name),
      keyboardType: field['type'] == 'number'
          ? TextInputType.number
          : field['type'] == 'date'
              ? TextInputType.datetime
              : TextInputType.text,
      decoration: InputDecoration(
        labelText: label,
        hintText: field['type'] == 'date' ? 'YYYY-MM-DD' : null,
      ),
      onChanged: (value) => _answers[name] = value,
    );
  }

  @override
  Widget build(BuildContext context) {
    if (widget.fields.isEmpty) return const SizedBox.shrink();
    return Container(
      margin: const EdgeInsets.only(bottom: AppSpacing.s16),
      padding: const EdgeInsets.all(AppSpacing.s16),
      decoration: BoxDecoration(
        color: HealthOsTokens.bgSurface,
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: HealthOsTokens.borderHairline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TranslatedText(
            'We need a little more information',
            style: context.appText.headlineSmall,
          ),
          for (final field in widget.fields) ...[
            const SizedBox(height: AppSpacing.s12),
            _input(field),
          ],
          if (_error != null) ...[
            const SizedBox(height: AppSpacing.s8),
            TranslatedText(_error!, style: context.appText.bodySmall),
          ],
          const SizedBox(height: AppSpacing.s12),
          FilledButton(
            onPressed: _sending ? null : _send,
            child: TranslatedText(_sending ? 'Sending...' : 'Send answers'),
          ),
        ],
      ),
    );
  }
}
