// Appointment proposals. A linked property is identified by its complete
// legacyInventory key, never by a translated name or a third-party reference.
const leadIds = [1, 2, 3];

function resolveInterest(rows, { propertyKey, unitId }) {
  const matches = rows.filter(row => row.key === propertyKey);
  if (matches.length !== 1) return null;
  const [property] = matches;
  if (unitId == null) return { property, unit:null };
  if (!String(unitId).trim()) return null;
  const units = (property.unitRows ?? []).filter(u => u.id != null && String(u.id) === String(unitId));
  return units.length === 1 ? { property, unit:units[0] } : null;
}

function hasOpen(tasks, { propertyKey, unitId, leadId }) {
  return tasks.some(task => task.completedAt == null && task.propertyKey === propertyKey &&
    task.leadId === leadId && String(task.unitId ?? '') === String(unitId ?? ''));
}

function addFollowUp(tasks, rows, choice, now, availableLeads=leadIds) {
  const { propertyKey, unitId, leadId, delay } = choice;
  if (!availableLeads.includes(leadId) || !resolveInterest(rows, choice) || hasOpen(tasks, choice) ||
      !Number.isFinite(now)) return tasks;

  // Calendar days follow local time across daylight savings changes.
  const due = new Date(now);
  if (delay === 'hour') due.setTime(now + 3600000);
  else if (delay === 'tomorrow' || delay === 'days') due.setDate(due.getDate() + (delay === 'tomorrow' ? 1 : 3));
  else return tasks;
  if (!Number.isFinite(due.getTime())) return tasks;
  return [...tasks, {
    id:tasks.length + 1, leadId, propertyKey, unitId:unitId ?? null,
    createdAt:now, dueAt:due.getTime(), completedAt:null,
  }];
}

function complete(tasks, id, now) {
  if (!Number.isFinite(now) || !tasks.some(t => t.id === id && t.completedAt == null)) return tasks;
  return tasks.map(t => t.id === id ? { ...t, completedAt:now } : t);
}

function ordered(tasks) {
  return [...tasks].sort((a,b) => {
    if (a.completedAt == null && b.completedAt == null) return a.dueAt - b.dueAt;
    if (a.completedAt == null) return -1;
    if (b.completedAt == null) return 1;
    return b.completedAt - a.completedAt;
  });
}

module.exports = { leadIds, addFollowUp, complete, resolveInterest, hasOpen, ordered };
