// node --test native/inventory.test.cjs — no application bootstrap, network or real records.
const test = require('node:test');
const assert = require('node:assert/strict');
const { catalogue, inventoryPage } = require('./inventory');

test('all pages partition the synthetic catalogue once', () => {
  const { pages } = inventoryPage({});
  const ids = Array.from({ length: pages }, (_, page) => inventoryPage({ page }).items)
    .flat().map(x => x.id);
  assert.ok(pages > 1);
  assert.deepEqual(ids, catalogue.map(x => x.id));
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(inventoryPage({ page: -1 }).page, 0);
});

test('listings and off-plan are disjoint, with a clamped page for narrowed filters', () => {
  const active = inventoryPage({ kind: 'listing', page: 500 });
  const planned = inventoryPage({ kind: 'offplan' });
  assert.equal(active.total + planned.total, catalogue.length);
  assert.equal(active.page, active.pages - 1);
  assert.ok(active.items.every(x => x.kind === 'listing'));
  assert.ok(planned.items.every(x => x.kind === 'offplan' && x.available <= x.units));
});

test('both languages, Arabic digits and diacritics match the same records', () => {
  const a = inventoryPage({ text: 'دُبي' });
  const b = inventoryPage({ text: '  DUBAI ' });
  assert.ok(a.total > 0 && a.total < catalogue.length);
  assert.deepEqual(a.items, b.items);
  assert.equal(inventoryPage({ text: 'BRQ-٠٠١' }).total, 1);
  assert.deepEqual(inventoryPage({ text: 'nowhere', page: 4 }),
    { items: [], total: 0, pages: 1, page: 0 });
});

const { legacyInventory, formatPrice, planLines } = require('./inventory');

test('same project and listing ID keep independent rows, zeros and exact source dates', () => {
  const at = '2023-03-20T00:00:00+04:00';
  const source = {
    listings: [{ id: 0, title: 'Studio', listing_type: 'rent', reference_number: 'U-0',
      bedrooms: 0, bathrooms: 0, area_sqft: '771.50', currency: 'USD', price: 0, price_recorded_at: at }],
    offplan_projects: [{ id: 0, name: 'Phase 0', source: 'feed', source_id: 0, external_id: 'ALT-0',
      total_units: 0, sold_units: 0, price_from: null, price_to: '12000.25', price_recorded_at: null }],
  };
  const before = JSON.stringify(source);
  const [unit, project] = legacyInventory(source);
  assert.notEqual(unit.key, project.key);
  assert.equal(unit.id, 0);
  assert.equal(unit.rooms, 0);
  assert.equal(unit.areaSqft, '771.50');
  assert.equal(unit.priceAt, at);
  assert.equal(formatPrice(unit, 'en'), '0 USD');
  assert.equal(project.sourceId, 0);
  assert.equal(project.sold, 0);
  assert.equal(project.units, 0);
  assert.equal(project.available, null);
  assert.equal(project.priceAt, null);
  assert.equal(formatPrice(project, 'en'), 'Up to 12,000.25');
  assert.equal(JSON.stringify(source), before);
  for (const text of ['ALT-0', 'U-0']) assert.equal(inventoryPage({rows: [unit, project], text}).total, 1);
});

test('unreported values stay unknown; prices and zero payment steps keep precision', () => {
  const [unit, project] = legacyInventory({
    listings: [{id: 1, title: 'NO PRICE', price: null}],
    offplan_projects: [{id: 1, total_units: 8, sold_units: 2, available_units: 0, currency: 'AED',
      price_from: '0.00', price_to: '1120000.50', payment_plan: {steps:[{percentage:0, amount:0}]}}],
  });
  assert.equal(formatPrice(unit, 'ar'), '—');
  assert.equal(unit.rooms, null);
  assert.equal(unit.offer, null);
  assert.equal(project.available, 0);
  assert.equal(formatPrice(project, 'en'), '0.00 – 1,120,000.50 AED');
  assert.match(planLines(project.plan, 'en').join(' '), /0%.*0/);
  assert.equal(planLines('30/70', 'ar')[0], '30/70');
  assert.deepEqual(planLines({}, 'en'), []);
});

test('unnormalised children attach only to their exact tenant + project, not source ID', () => {
  const rows = legacyInventory({
    offplan_projects: [{id:'p', organization_id:'A', name:'Phase A', source_id:'77', payment_plan:{}},
      {id:'p', organization_id:'B', name:'Phase B', source_id:'77'}],
    offplan_source_data:[{project_id:'p', organization_id:'A', original:{id:77, sections:{
      units:{status:200,data:{count:2,results:[{id:0,price:0,bedrooms:0, size: 150}]}},
      payment_plan:{status:200,data:{steps:[{percentage:15,date:'2028-01-01'}]}},
    }}}],
  });
  assert.notEqual(rows[0].key, rows[1].key);
  assert.equal(rows[0].unitRows[0].price,0);
  assert.equal(rows[0].partial,true);
  assert.match(planLines(rows[0].plan, 'ar').join(' '), /15%.*2028-01-01/);
  assert.equal(rows[1].unitRows, null);
  assert.equal(rows[1].plan,null);
  assert.equal(inventoryPage({rows, text:'77'}).total, 2);
});

test('reject ambiguous IDs, orphan children and conflicting source identities', () => {
  assert.throws(() => legacyInventory({listings:[{id:0},{id:'0'}]}), /Duplicate/);
  assert.throws(() => legacyInventory({offplan_projects:[{name:'X'}]}), /Missing/);
  assert.throws(() => legacyInventory({offplan_source_data:[{project_id:'unknown'}]}), /Missing/);
  assert.throws(() => legacyInventory({offplan_projects:[{id:'a',source:'demo',source_id:7},
    {id:'b',source:'demo',source_id:'7'}]}), /Duplicate/);
  assert.throws(() => legacyInventory({offplan_projects:[{id:1,source_id:'2',original:{id:3}}]}), /mismatch/);
});
