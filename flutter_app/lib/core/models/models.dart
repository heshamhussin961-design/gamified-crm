/// Typed models for CRM data. All fromJson constructors are null-safe.

class Lead {
  final String id;
  final String name;
  final String phone;
  final String email;
  final String status;
  final String source;
  final String? location;
  final double? budget;
  final String? notes;
  final String? assignedTo;
  final String? updatedAt;
  final String? createdAt;

  Lead({
    required this.id, required this.name, this.phone = '', this.email = '',
    this.status = 'new', this.source = '', this.location, this.budget,
    this.notes, this.assignedTo, this.updatedAt, this.createdAt,
  });

  factory Lead.fromJson(Map<String, dynamic> j) => Lead(
    id: (j['id'] ?? '').toString(),
    name: j['name'] ?? j['full_name'] ?? '',
    phone: j['phone'] ?? '',
    email: j['email'] ?? '',
    status: j['status'] ?? 'new',
    source: j['source'] ?? '',
    location: j['preferred_location'] ?? j['location'],
    budget: (j['budget'] is num) ? (j['budget'] as num).toDouble() : null,
    notes: j['notes']?.toString(),
    assignedTo: j['assigned_to']?.toString(),
    updatedAt: j['updated_at'],
    createdAt: j['created_at'],
  );
}

class Employee {
  final String id;
  final String fullName;
  final String email;
  final String role;
  final int level;
  final String title;
  final int totalXp;
  final int coins;
  final int totalCalls;
  final int totalDeals;
  final int totalMeetings;
  final int stamina;
  final int maxStamina;
  final String? avatarUrl;

  Employee({
    required this.id, required this.fullName, this.email = '', this.role = 'sales_agent',
    this.level = 1, this.title = '', this.totalXp = 0, this.coins = 0,
    this.totalCalls = 0, this.totalDeals = 0, this.totalMeetings = 0,
    this.stamina = 100, this.maxStamina = 100, this.avatarUrl,
  });

  factory Employee.fromJson(Map<String, dynamic> j) => Employee(
    id: (j['id'] ?? '').toString(),
    fullName: j['full_name'] ?? j['name'] ?? '',
    email: j['email'] ?? '',
    role: j['role'] ?? 'sales_agent',
    level: j['level'] ?? 1,
    title: j['title'] ?? '',
    totalXp: j['total_xp'] ?? 0,
    coins: j['syb_coins'] ?? j['coins'] ?? 0,
    totalCalls: j['total_calls'] ?? 0,
    totalDeals: j['total_deals'] ?? 0,
    totalMeetings: j['total_meetings'] ?? 0,
    stamina: j['stamina'] ?? j['current_stamina'] ?? 100,
    maxStamina: j['max_stamina'] ?? 100,
    avatarUrl: j['avatar_url'],
  );
}

class Quest {
  final String id;
  final String title;
  final String description;
  final int progress;
  final int target;
  final int xpReward;
  final int coinReward;
  final bool completed;

  Quest({
    required this.id, required this.title, this.description = '',
    this.progress = 0, this.target = 1, this.xpReward = 0, this.coinReward = 0,
    this.completed = false,
  });

  factory Quest.fromJson(Map<String, dynamic> j) => Quest(
    id: (j['id'] ?? '').toString(),
    title: j['title'] ?? j['quest_title'] ?? '',
    description: j['description'] ?? '',
    progress: j['progress'] ?? 0,
    target: j['target'] ?? 1,
    xpReward: j['xp_reward'] ?? 0,
    coinReward: j['coin_reward'] ?? 0,
    completed: j['completed'] == true || (j['progress'] ?? 0) >= (j['target'] ?? 1),
  );
}

class StoreItem {
  final String id;
  final String name;
  final String description;
  final int cost;
  final String type;
  final String? icon;

  StoreItem({
    required this.id, required this.name, this.description = '',
    this.cost = 0, this.type = '', this.icon,
  });

  factory StoreItem.fromJson(Map<String, dynamic> j) => StoreItem(
    id: (j['id'] ?? '').toString(),
    name: j['name'] ?? j['item_name'] ?? '',
    description: j['description'] ?? '',
    cost: j['cost'] ?? j['price'] ?? 0,
    type: j['type'] ?? j['item_type'] ?? j['category'] ?? '',
    icon: j['icon'],
  );
}

class Badge {
  final String id;
  final String name;
  final String description;
  final String? icon;
  final String? earnedAt;

  Badge({required this.id, required this.name, this.description = '', this.icon, this.earnedAt});

  factory Badge.fromJson(Map<String, dynamic> j) => Badge(
    id: (j['id'] ?? '').toString(),
    name: j['name'] ?? j['badge_name'] ?? '',
    description: j['description'] ?? '',
    icon: j['icon'],
    earnedAt: j['earned_at'] ?? j['created_at'],
  );
}

class Competition {
  final String id;
  final String name;
  final String description;
  final String status;
  final String metric;
  final List<dynamic> participants;

  Competition({
    required this.id, required this.name, this.description = '',
    this.status = 'active', this.metric = '', this.participants = const [],
  });

  factory Competition.fromJson(Map<String, dynamic> j) => Competition(
    id: (j['id'] ?? '').toString(),
    name: j['name'] ?? '',
    description: j['description'] ?? '',
    status: j['status'] ?? 'active',
    metric: j['metric'] ?? '',
    participants: j['participants'] ?? j['scores'] ?? [],
  );
}

class ActivityEvent {
  final String id;
  final String action;
  final String employeeName;
  final String? avatarUrl;
  final int xpEarned;
  final String createdAt;
  final Map<String, dynamic>? details;

  ActivityEvent({
    required this.id, required this.action, this.employeeName = '',
    this.avatarUrl, this.xpEarned = 0, this.createdAt = '', this.details,
  });

  factory ActivityEvent.fromJson(Map<String, dynamic> j) {
    final emp = j['employees'] as Map<String, dynamic>?;
    return ActivityEvent(
      id: (j['id'] ?? '').toString(),
      action: j['event_type'] ?? j['action'] ?? '',
      employeeName: emp?['full_name'] ?? j['employee_name'] ?? j['full_name'] ?? '',
      avatarUrl: emp?['avatar_url'],
      xpEarned: j['xp_earned'] ?? 0,
      createdAt: j['created_at'] ?? '',
      details: j['details'] is Map ? j['details'] : null,
    );
  }
}

class Squad {
  final String id;
  final String name;
  final String? motto;
  final List<dynamic> members;

  Squad({required this.id, required this.name, this.motto, this.members = const []});

  factory Squad.fromJson(Map<String, dynamic> j) => Squad(
    id: (j['id'] ?? '').toString(),
    name: j['name'] ?? '',
    motto: j['motto'],
    members: j['members'] ?? [],
  );
}
