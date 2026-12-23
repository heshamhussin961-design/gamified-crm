// Exercise the actual /admin list and pager without loading the CRM or using a network.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../static/js/app/02-lead-reassign.js'), 'utf8');

function leadList(api) {
  const elements = {};
  const get = id => elements[id] ??= { value: '', addEventListener() {} };
  const ui = vm.createContext({
    api, URLSearchParams, leadsPage: 115, LEADS_PER_PAGE: 25, selectedLeadIds: new Set(),
    document: { getElementById: get }, $: selector => get(selector.slice(1)),
    __on: () => '', ensureEmpNames() {}, updateLeadSelectionUI() {},
    drawLeads: rows => { get('leads-body').textContent = rows[0]?.id || ''; },
  });
  vm.runInContext(source, ui);
  ui.esc = String;
  ui.ensureLeadFormLists = ui.ensureAgentsPanel = () => {};
  return { ui, get };
}

test('server resets a stale page before numbering rows and enabling navigation', async () => {
  const requests = [];
  const { ui, get } = leadList(url => {
    requests.push(new URL(url, 'https://crm.invalid').searchParams.get('page'));
    return { page: requests.length, total: 824, leads: Array(25).fill({ id: 'lead' }) };
  });
  await ui.loadLeads();
  assert.equal(ui.leadsPage, 1);
  assert.equal(get('leads-prev').disabled, true);
  assert.equal(get('leads-next').disabled, false);
  assert.match(get('leads-info').textContent, /1–25/);
  assert.match(get('leads-pages').innerHTML, /btn-primary[^>]*>1<\/button>/);
  ui.leadsPage++;
  await ui.loadLeads();
  assert.deepEqual(requests, ['115', '2']);
  assert.match(get('leads-info').textContent, /26–50/);
});

test('all advanced filters retain their API names and values', async () => {
  let query;
  const { ui, get } = leadList(url => {
    query = new URL(url, 'https://crm.invalid').searchParams;
    return { page: 1, total: 0, leads: [] };
  });
  const fields = { employee: 'assigned_to', project: 'project_id', campaign: 'ad_campaign_id',
    source: 'source', quality: 'quality', 'date-from': 'date_from', 'date-to': 'date_to',
    developer: 'developer', offplan: 'offplan_project_id', 'property-type': 'property_type',
    rooms: 'rooms', nationality: 'nationality', community: 'community', 'meta-form': 'meta_form',
    'budget-min': 'budget_min', 'budget-max': 'budget_max' };
  for (const id of Object.keys(fields)) get('leads-filter-' + id).value = id;
  get('leads-filter-nationality').value = ' nationality ';
  await ui.loadLeads();
  for (const [id, key] of Object.entries(fields)) assert.equal(query.get(key), id);
  get('leads-filter-employee').value = '';
  vm.runInContext("selectedAgentId = 'team-member'", ui);
  await ui.loadLeads();
  assert.equal(query.get('assigned_to'), 'team-member');
});

test('zero results reset to one with both navigation buttons disabled', async () => {
  const { ui, get } = leadList(() => ({ page: 1, total: 0, leads: [] }));
  await ui.loadLeads();
  assert.equal(ui.leadsPage, 1);
  assert.equal(get('leads-prev').disabled, true);
  assert.equal(get('leads-next').disabled, true);
  assert.equal(get('leads-info').textContent, '');
});

test('a slow reset response cannot overwrite a newer page', async () => {
  let finish;
  const { ui, get } = leadList(() => new Promise(resolve => { finish = resolve; }));
  const stale = ui.loadLeads();
  ui.leadsPage = 2;
  ui.api = () => ({ page: 2, total: 26, leads: [{ id: 'new' }] });
  await ui.loadLeads();
  finish({ page: 1, total: 0, leads: [] });
  await stale;
  assert.equal(ui.leadsPage, 2);
  assert.equal(get('leads-body').textContent, 'new');
  assert.match(get('leads-info').textContent, /26–26/);
});

test('only the latest error can replace the list', async () => {
  let fail;
  const { ui, get } = leadList(() => new Promise((_, reject) => { fail = reject; }));
  const stale = ui.loadLeads();
  ui.api = async () => { throw new Error('current error'); };
  await ui.loadLeads();
  fail(new Error('stale error'));
  await stale;
  assert.match(get('leads-body').innerHTML, /current error/);
});
