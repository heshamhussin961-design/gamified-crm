const test = require('node:test');
const assert = require('node:assert/strict');
const { legacyInventory, catalogue } = require('./inventory');
const { addFollowUp, complete, resolveInterest, hasOpen, ordered } = require('./followUps');

const now = new Date(2027, 11, 31, 16, 45).getTime();
const choice = { leadId: 2, delay: 'tomorrow', propertyKey: catalogue[1].key, unitId: 'A-1' };

test('follow-ups only link an exact property and optionally an exact child unit', () => {
  const before = JSON.stringify(catalogue);
  const [task] = addFollowUp([], catalogue, choice, now);
  const { property, unit } = resolveInterest(catalogue, task);
  assert.equal(property.id, 'BRQ-002');
  assert.equal(unit.id, 'A-1');
  assert.equal(unit.price, null);
  assert.equal(task.leadId, 2);
  assert.equal(task.dueAt, new Date(2028, 0, 1, 16, 45).getTime());
  assert.equal(JSON.stringify(catalogue), before);
});

test('table, organization and nested unit identity stay distinct for reused IDs and zero values', () => {
  const inventory = legacyInventory({
    listings:[{ id:2, organization_id:'a', price:0 }, { id:2, organization_id:'b', price:12 }],
    offplan_projects:[{ id:2, organization_id:'a', price_from:11, original:{
      sections:{ units:{ status:200, data:[{ id:0, price:0 }] } },
    } }],
  });
  let tasks = [];
  for (const property of inventory) {
    tasks = addFollowUp(tasks, inventory, { ...choice, propertyKey:property.key, unitId:null }, now);
  }
  const unitChoice = { ...choice, propertyKey:inventory[2].key, unitId:0 };
  tasks = addFollowUp(tasks, inventory, unitChoice, now);
  assert.equal(tasks.length, 4);
  assert.deepEqual(tasks.map(task => resolveInterest(inventory, task).property.price), [0,12,11,11]);
  assert.equal(resolveInterest(inventory, tasks[3]).unit.price, 0);
  assert.ok(hasOpen(tasks, { ...unitChoice, unitId:'0' }));
  assert.equal(resolveInterest(inventory.slice(1), tasks[0]), null);
});

test('missing or ambiguous targets and invalid choices cannot silently link to a project', () => {
  const empty = Object.freeze([]);
  for (const edit of [{leadId:9}, {propertyKey:'missing'}, {unitId:''}, {unitId:'unknown'},
      {delay:'bad'}, {propertyKey:catalogue[0].key}]) {
    assert.equal(addFollowUp(empty,catalogue,{...choice,...edit},now),empty);
  }
  assert.equal(addFollowUp(empty,[...catalogue,catalogue[1]],choice,now),empty);
  assert.equal(addFollowUp(empty,catalogue,choice,NaN),empty);
});

test('duplicate presses are idempotent and later appointments retain the completed history', () => {
  const first = Object.freeze(addFollowUp([], catalogue, choice, now));
  Object.freeze(first[0]);
  assert.equal(addFollowUp(first, catalogue, {...choice,delay:'hour'}, now), first);
  const second = addFollowUp(first, catalogue, {...choice,leadId:1,delay:'hour'}, now);
  assert.deepEqual(ordered(second).map(x => x.leadId), [1,2]);
  const done = complete(second, second[1].id, now + 15);
  assert.deepEqual(ordered(done).map(x => x.leadId), [2,1]);
  assert.equal(complete(done, second[1].id, now + 20), done);
  assert.equal(second[1].completedAt, null);
  const again = addFollowUp(done, catalogue, {...choice,leadId:1,delay:'days'}, now + 60);
  assert.equal(again.length, 3);
  assert.equal(again[1].completedAt, now + 15);
  assert.equal(new Set(again.map(x => x.id)).size, 3);
});
