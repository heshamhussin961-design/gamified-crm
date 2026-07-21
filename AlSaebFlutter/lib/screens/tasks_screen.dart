import 'package:flutter/material.dart';
import '../api.dart';

class TasksScreen extends StatefulWidget {
  const TasksScreen({super.key});
  @override
  State<TasksScreen> createState() => _TasksScreenState();
}

class _TasksScreenState extends State<TasksScreen> {
  late Future<List> _future;

  @override
  void initState() {
    super.initState();
    _future = Api.quests();
  }

  Future<void> _refresh() async {
    setState(() => _future = Api.quests());
    await _future;
  }

  Future<void> _complete(String id) async {
    try {
      await Api.completeQuest(id);
      _refresh();
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  @override
  Widget build(BuildContext context) {
    const gold = Color(0xFFD4AF37);
    return RefreshIndicator(
      onRefresh: _refresh,
      child: FutureBuilder<List>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          final quests = snap.data ?? [];
          if (quests.isEmpty) {
            return ListView(children: const [
              SizedBox(height: 120),
              Center(child: Text('لا توجد مهام حالية')),
            ]);
          }
          return ListView.separated(
            padding: const EdgeInsets.all(12),
            itemCount: quests.length,
            separatorBuilder: (_, __) => const SizedBox(height: 8),
            itemBuilder: (context, i) {
              final q = quests[i] as Map;
              final done = q['completed'] == true || q['status'] == 'completed';
              return Card(
                child: ListTile(
                  leading: Icon(done ? Icons.check_circle : Icons.flag_outlined,
                      color: done ? Colors.green : gold),
                  title: Text(q['title'] ?? q['name'] ?? 'مهمة'),
                  subtitle: q['description'] != null ? Text(q['description']) : null,
                  trailing: done
                      ? const Text('تمت', style: TextStyle(color: Colors.green))
                      : TextButton(
                          onPressed: () => _complete(q['id'].toString()),
                          child: const Text('إنهاء'),
                        ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
