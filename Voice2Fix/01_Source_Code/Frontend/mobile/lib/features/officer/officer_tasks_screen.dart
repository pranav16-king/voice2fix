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

  Future<void> _requestTransfer(Map<String, dynamic> task) async {
    final options = (task['transfer_options'] as List<dynamic>? ?? const <dynamic>[])
        .map((row) => Map<String, dynamic>.from(row as Map))
        .toList();
    if (options.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No eligible receiving department is available for this task.')),
      );
      return;
    }
    final reason = TextEditingController();
    String? selected = options.first['department_id']?.toString();
    final result = await showDialog<({String departmentId, String reason})>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          title: const Text('Request task hand-off'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: <Widget>[
              DropdownButtonFormField<String>(
                initialValue: selected,
                decoration: const InputDecoration(labelText: 'Receiving department'),
                items: options.map((row) => DropdownMenuItem<String>(
                  value: row['department_id'].toString(),
                  child: Text(row['department'].toString(), overflow: TextOverflow.ellipsis),
                )).toList(),
                onChanged: (value) => setDialogState(() => selected = value),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: reason,
                onChanged: (_) => setDialogState(() {}),
                minLines: 2,
                maxLines: 4,
                maxLength: 500,
                decoration: const InputDecoration(
                  labelText: 'Reason for hand-off',
                  hintText: 'Explain why this department should take the task.',
                ),
              ),
            ],
          ),
          actions: <Widget>[
            TextButton(onPressed: () => Navigator.of(dialogContext).pop(), child: const Text('Cancel')),
            FilledButton(
              onPressed: selected == null || reason.text.trim().length < 5
                  ? null
                  : () => Navigator.of(dialogContext).pop((
                      departmentId: selected!, reason: reason.text.trim(),
                    )),
              child: const Text('Review request'),
            ),
          ],
        ),
      ),
    );
    reason.dispose();
    if (result == null) return;
    try {
      await ref.read(apiClientProvider).post<dynamic>(
        '/api/tasks/${task['task_id']}/transfer',
        data: <String, dynamic>{
          'department_id': result.departmentId,
          'reason': result.reason,
          'description': '',
        },
      );
      await _load();
    } on ApiException catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  Future<void> _answerTransfer(Map<String, dynamic> task, {required bool accept}) async {
    final transferId = task['pending_transfer_id']?.toString();
    if (transferId == null || transferId.isEmpty) return;
    String note = '';
    if (!accept) {
      final controller = TextEditingController();
      final result = await showDialog<String>(
        context: context,
        builder: (dialogContext) => StatefulBuilder(
          builder: (context, setDialogState) => AlertDialog(
            title: const Text('Decline hand-off'),
            content: TextField(
              controller: controller,
              onChanged: (_) => setDialogState(() {}),
              minLines: 2,
              maxLines: 4,
              maxLength: 500,
              decoration: const InputDecoration(labelText: 'Reason (required)'),
            ),
            actions: <Widget>[
              TextButton(onPressed: () => Navigator.of(dialogContext).pop(), child: const Text('Cancel')),
              FilledButton(
                onPressed: controller.text.trim().length < 5
                    ? null
                    : () => Navigator.of(dialogContext).pop(controller.text.trim()),
                child: const Text('Decline'),
              ),
            ],
          ),
        ),
      );
      controller.dispose();
      if (result == null) return;
      note = result;
    } else {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Accept hand-off?'),
          content: const Text('Your department will become responsible for this task if you accept.'),
          actions: <Widget>[
            TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: const Text('Accept')),
          ],
        ),
      );
      if (confirmed != true) return;
    }
    try {
      await ref.read(apiClientProvider).post<dynamic>(
        '/api/transfers/$transferId/${accept ? 'accept' : 'reject'}',
        data: <String, dynamic>{'note': note},
      );
      await _load();
    } on ApiException catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.message)));
    }
  }

  Future<String?> _upload(Map<String, dynamic> task, CapturedEvidence evidence) async {
    try {
      await ref.read(apiClientProvider).uploadMultipart<dynamic>(
        '/api/grievances/${task['ticket_id']}/evidence',
        fields: evidence.fields(task['task_id'].toString()),
        files: <MultipartFileEntry>[
          if (evidence.before != null)
            MultipartFileEntry(fieldName: 'before', filename: 'before.jpg', bytes: evidence.before!),
          MultipartFileEntry(fieldName: 'after', filename: 'after.jpg', bytes: evidence.after),
        ],
      );
      return null;
    } on ApiException catch (error) {
      return error.message;
    }
  }

  Future<void> _capture(Map<String, dynamic> task) async {
    var hasCitizenBeforePhoto = false;
    var citizenBeforePhotoCount = 0;
    final ticketId = task['ticket_id']?.toString() ?? '';
    if (ticketId.isNotEmpty) {
      try {
        final response = await ref
            .read(apiClientProvider)
            .get<Map<String, dynamic>>('/api/grievances/$ticketId/evidence');
        final photos = response.data?['complaint_photos'] as List<dynamic>?;
        citizenBeforePhotoCount = photos?.length ?? 0;
        hasCitizenBeforePhoto = citizenBeforePhotoCount > 0;
      } catch (_) {
        hasCitizenBeforePhoto = false;
        citizenBeforePhotoCount = 0;
      }
    }
    if (!mounted) return;
    final sent = await Navigator.of(context).push<bool>(MaterialPageRoute<bool>(
      builder: (_) => EvidenceCaptureScreen(
        taskTitle: task['title']?.toString() ?? '',
        hasCitizenBeforePhoto: hasCitizenBeforePhoto,
        citizenBeforePhotoCount: citizenBeforePhotoCount,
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
    final now = DateTime.now();
    final next = pickNextTask(tasks);
    final overdue = tasks.where((t) => isOverdue(t, now)).length;
    final dueToday = tasks.where((t) => isDueToday(t, now)).length;
    Widget card(Map<String, dynamic> task) => OfficerTaskCard(
          task: task,
          onStatus: (status) => _setStatus(task, status),
          onEvidence: () => _capture(task),
          onTransfer: () => _requestTransfer(task),
          onAcceptTransfer: () => _answerTransfer(task, accept: true),
          onRejectTransfer: () => _answerTransfer(task, accept: false),
        );
    final others = tasks.where((t) => !identical(t, next)).toList();
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(12),
        children: <Widget>[
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: <Widget>[
              Chip(label: Text('Open: ${tasks.length}')),
              Chip(label: Text('Due today: $dueToday')),
              Chip(label: Text('Overdue: $overdue')),
            ],
          ),
          if (next != null) ...<Widget>[
            const SizedBox(height: 12),
            Text('Do this next', style: Theme.of(context).textTheme.titleLarge),
            card(next),
          ],
          if (others.isNotEmpty) ...<Widget>[
            const SizedBox(height: 12),
            Text(next == null ? 'Your tasks' : 'Other tasks',
                style: Theme.of(context).textTheme.titleMedium),
            ...others.map(card),
          ],
        ],
      ),
    );
  }
}

DateTime? _deadlineOf(Map<String, dynamic> task) =>
    DateTime.tryParse(task['deadline']?.toString() ?? '')?.toLocal();

bool isOverdue(Map<String, dynamic> task, DateTime now) =>
    _deadlineOf(task)?.isBefore(now) ?? false;

bool isDueToday(Map<String, dynamic> task, DateTime now) {
  final due = _deadlineOf(task);
  return due != null && !due.isBefore(now) && DateUtils.isSameDay(due, now);
}

/// The task to put on top: the first one the officer can act on now.
/// The server sends tasks sorted by deadline, so overdue work comes first.
Map<String, dynamic>? pickNextTask(List<Map<String, dynamic>> tasks) {
  const actionable = <String>{'READY', 'ASSIGNED', 'REJECTED', 'IN_PROGRESS'};
  for (final task in tasks) {
    if (actionable.contains(task['status'])) return task;
  }
  return null;
}

class OfficerTaskCard extends StatelessWidget {
  const OfficerTaskCard({
    super.key,
    required this.task,
    required this.onStatus,
    required this.onEvidence,
    required this.onTransfer,
    required this.onAcceptTransfer,
    required this.onRejectTransfer,
  });

  final Map<String, dynamic> task;
  final void Function(String status) onStatus;
  final VoidCallback onEvidence;
  final VoidCallback onTransfer;
  final VoidCallback onAcceptTransfer;
  final VoidCallback onRejectTransfer;

  static String words(String value) =>
      value.isEmpty ? value : value[0] + value.substring(1).toLowerCase().replaceAll('_', ' ');

  @override
  Widget build(BuildContext context) {
    final status = task['status']?.toString() ?? '';
    final waiting = (task['waiting_for'] as List<dynamic>? ?? const <dynamic>[]).join(', ');
    final level = task['escalation_level'] as int? ?? 0;
    final deadline = task['deadline']?.toString() ?? '';
    final working = status == 'IN_PROGRESS';
    final incomingTransfer = task['incoming_transfer'] == true;
    final transferId = task['pending_transfer_id']?.toString();
    final transferOptions = task['transfer_options'] as List<dynamic>? ?? const <dynamic>[];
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
            if (incomingTransfer) ...[
              const SizedBox(height: 8),
              Text('Incoming from ${task['transfer_from'] ?? 'another department'}: ${task['transfer_reason'] ?? ''}'),
            ] else if (transferId != null && transferId.isNotEmpty)
              Text('Hand-off pending to ${task['transfer_target'] ?? 'receiving department'}'),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: <Widget>[
                if (!incomingTransfer && (status == 'READY' || status == 'ASSIGNED' || status == 'REJECTED'))
                  FilledButton(onPressed: () => onStatus('IN_PROGRESS'), child: const Text('Start work')),
                if (!incomingTransfer && working)
                  FilledButton(onPressed: () => onStatus('COMPLETED'), child: const Text('Work finished')),
                if (!incomingTransfer && (working || status == 'UNDER_REVIEW'))
                  OutlinedButton(onPressed: onEvidence, child: const Text('Add photos')),
                if (incomingTransfer) ...[
                  FilledButton(onPressed: onAcceptTransfer, child: const Text('Accept hand-off')),
                  OutlinedButton(onPressed: onRejectTransfer, child: const Text('Decline hand-off')),
                ] else if ((transferId == null || transferId.isEmpty) && transferOptions.isNotEmpty && status != 'HANDOFF_LOOP_DETECTED')
                  OutlinedButton(onPressed: onTransfer, child: const Text('Request hand-off')),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
