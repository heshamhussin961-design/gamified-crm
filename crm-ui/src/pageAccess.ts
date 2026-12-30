type Viewer = {role: string; perms?: {marketing?: boolean}};

const ROLE_ALLOW: Record<string, Set<string> | null> = {
  admin: null,
  owner: null,
  manager: new Set(['dashboard', 'my-account', 'leads', 'offers', 'lead-pool', 'distribute', 'workflow', 'listings', 'owners', 'offplan',
    'developers', 'external-sales', 'map', 'archive', 'transactions', 'accounts',
    'ads', 'campaigns', 'whatsapp', 'integrations', 'bot-chats', 'team', 'attendance', 'leaderboard', 'partnerships', 'kpi',
    'weekly-report', 'master-report', 'reports-center', 'ai-report', 'emp-report', 'staff-report', 'agent-chat', 'meetings',
    'feed', 'game', 'chat', 'solutions', 'job-apps']),
  sales_agent: new Set(['dashboard', 'my-account', 'leads', 'offers', 'listings', 'owners', 'offplan', 'developers', 'transactions',
    'external-sales', 'map', 'attendance', 'leaderboard',
    'partnerships', 'agent-chat', 'meetings', 'feed', 'game', 'chat']),
  telesales: new Set(['dashboard', 'my-account', 'leads', 'offers', 'listings', 'owners', 'offplan', 'developers', 'transactions',
    'external-sales', 'map', 'attendance', 'leaderboard',
    'partnerships', 'agent-chat', 'meetings', 'feed', 'game', 'chat']),
  accountant: new Set(['dashboard', 'my-account', 'accounts', 'transactions', 'attendance', 'chat', 'feed', 'agent-chat']),
};
for (const role of ['manager', 'sales_agent', 'telesales']) ROLE_ALLOW[role]?.add('market-data');
const OWNER_ONLY = new Set(['activity', 'rental-settings']);
const MARKETING = new Set(['ads', 'campaigns']);

// Shared by the menu, direct routes, notifications and in-page shortcuts.
// API decorators still make the decision for every request.
export function roleAllows(me: Viewer | null, view: string) {
  if (!me) return false;
  if (!Object.prototype.hasOwnProperty.call(ROLE_ALLOW, me.role)) return view === 'my-account';
  if (view === 'notifications') return true;
  if (OWNER_ONLY.has(view)) return me.role === 'owner';
  if (MARKETING.has(view)) return me.perms?.marketing ?? (me.role === 'admin' || me.role === 'owner');
  const allowed = ROLE_ALLOW[me.role];
  return allowed === null || allowed.has(view === 'targets' || view === 'virtual-office' ? 'team' : view === 'shared-projects' ? 'dashboard' : view);
}

const legacyAliases = new Map([
  ['lead-detail', 'leads'], ['projects', 'campaigns'], ['game-events', 'game'],
  ['rotation', 'distribute'], ['att-monthly', 'attendance'],
]);

export function legacyDestination(hash: string, pages: ReadonlyMap<string, string>) {
  const match = /^#([\w-]+)(?:\/([\w-]+))?$/.exec(hash);
  if (!match) return null;
  const [, name, id] = match;
  const path = pages.get(legacyAliases.get(name) ?? name);
  if (!path || (id && name !== 'lead-detail')) return null;
  if (id) return path + '/' + id;
  if (name === 'rotation') return path + '?tab=rules';
  if (name === 'att-monthly') return path + '?tab=month';
  return path;
}
