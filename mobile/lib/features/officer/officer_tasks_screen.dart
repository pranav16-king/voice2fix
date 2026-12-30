import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/network/api_client.dart';
import '../auth/auth_provider.dart';
import 'evidence_capture_screen.dart';

/// The officer's work list on the phone: status updates and field evidence.
class OfficerTasksScreen extends ConsumerStatefulWidget {
  const OfficerTasksScreen({super.key});

  @override
  ConsumerState<OfficerTasksScreen> createState() => _OfficerTasksScreenState();
}

class _OfficerTasksScreenState extends ConsumerState<OfficerTasksScreen> {
  List<Map<String, dynamic>>? _tasks;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final response = await ref.read(apiClientProvider).get<Map<String, dynamic>>('/api/tasks/mine');
      final rows = (response.data?['tasks'] as List<dynamic>? ?? const <dynamic>[])
          .map((row) => Map<String, dynamic>.from(row as Map))
          .toList();
      if (mounted) {
        setState(() {
          _tasks = rows;
          _error = null;
        });
      }
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    }
  }

  Future<void> _setStatus(Map<String, dynamic> task, String status) async {
    try {
      await ref.read(apiClientProvider).post<dynamic>(
        '/api/tasks/${task['task_id']}/status',
        data: <String, dynamic>{
          'status': status,
          if (status == 'COMPLETED') 'note': 'Work finished, reported from the field.',
        },
      );
      await _load();
    } on ApiException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
      }
    }
  }

  Future<String?> _upload(Map<String, dynamic> task, CapturedEvidence evidence) async {
    try {
      await ref.read(apiClientProvider).uploadMultipart<dynamic>(
        '/api/grievances/${task['ticket_id']}/evidence',
        fields: evidence.fields(task['task_id'].toString()),
        files: <MultipartFileEntry>[
          MultipartFileEntry(fieldName: 'before', filename: 'before.jpg', bytes: evidence.before),
          MultipartFileEntry(fieldName: 'after', filename: 'after.jpg', bytes: evidence.after),
        ],
      );
      return null;
    } on ApiException catch (error) {
      return error.message;
    }
  }

  Future<void> _capture(Map<String, dynamic> task) async {
    final sent = await Navigator.of(context).push<bool>(MaterialPageRoute<bool>(
      builder: (_) => EvidenceCaptureScreen(
        taskTitle: task['title'].toString(),
        onSubmit: (evidence) => _upload(task, evidence),
      ),
    ));
    if (sent == true && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Evidence sent for review.')),
      );
      await _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('My tasks'),
        actions: <Widget>[
          IconButton(tooltip: 'Refresh', onPressed: _load, icon: const Icon(Icons.refresh)),
          IconButton(
            tooltip: 'Sign out',
            onPressed: () => ref.read(authProvider.notifier).logout(),
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: _body(),
    );
  }

  Widget _body() {
    if (_error != null) return Center(child: Text(_error!, textAlign: TextAlign.center));
    final tasks = _tasks;
    if (tasks == null) return const Center(child: CircularProgressIndicator());
    if (tasks.isEmpty) return const Center(child: Text('No open tasks for you.'));
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        padding: const EdgeInsets.all(12),
        itemCount: tasks.length,
        itemBuilder: (_, index) => OfficerTaskCard(
          task: tasks[index],
          onStatus: (status) => _setStatus(tasks[index], status),
          onEvidence: () => _capture(tasks[index]),
        ),
      ),
    );
  }
}

class OfficerTaskCard extends StatelessWidget {
  const OfficerTaskCard({
    super.key,
    required this.task,
    required this.onStatus,
    required this.onEvidence,
  });

  final Map<String, dynamic> task;
  final void Function(String status) onStatus;
  final VoidCallback onEvidence;

  static String words(String value) =>
      value.isEmpty ? value : value[0] + value.substring(1).toLowerCase().replaceAll('_', ' ');

  @override
  Widget build(BuildContext context) {
    final status = task['status']?.toString() ?? '';
    final waiting = (task['waiting_for'] as List<dynamic>? ?? const <dynamic>[]).join(', ');
    final level = task['escalation_level'] as int? ?? 0;
    final deadline = task['deadline']?.toString() ?? '';
    final working = status == 'IN_PROGRESS';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Text(task['title']?.toString() ?? '', style: Theme.of(context).textTheme.titleMedium),
            Text('${task['ticket_id']} · ${task['department']}'),
            Text('Status: ${words(status)}'),
            if (deadline.length >= 10) Text('Due: ${deadline.substring(0, 10)}'),
            if (waiting.isNotEmpty) Text('Waiting for: $waiting'),
            if (level > 0) Text('Escalated (level $level)'),
            if (task['needs_human'] == true) const Text('A senior officer must act'),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: <Widget>[
                if (status == 'READY' || status == 'ASSIGNED' || status == 'REJECTED')
                  FilledButton(onPressed: () => onStatus('IN_PROGRESS'), child: const Text('Start work')),
                if (working)
                  FilledButton(onPressed: () => onStatus('COMPLETED'), child: const Text('Work finished')),
                if (working || status == 'UNDER_REVIEW')
                  OutlinedButton(onPressed: onEvidence, child: const Text('Add photos')),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
