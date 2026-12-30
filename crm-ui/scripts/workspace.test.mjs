import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import { test } from 'node:test';
import {views, pages} from './screens.mjs';
import { legacyDestination, roleAllows } from '../src/pageAccess.ts';
import {canOpen} from '../../apps/mobile/src/workspace.ts';

test('every old screen leads to a declared modern page and no hash is treated as a URL', () => {
  assert.ok(views.length >= 46 && pages.size >= 48);
  for (const name of views) {
    const path = legacyDestination('#' + name, pages);
    assert.ok([...pages.values()].includes(path?.split('?')[0]), name);
  }
  assert.equal(legacyDestination('#lead-detail/abc-123', pages), '/leads/abc-123');
  assert.equal(legacyDestination('#rotation', pages), '/distribute?tab=rules');
  assert.equal(legacyDestination('#att-monthly', pages), '/attendance?tab=month');
  for (const fragment of ['#lead-detail/..', '#lead-detail/../me', '#leads/other', '#//foreign', '#constructor', '#never', ''])
    assert.equal(legacyDestination(fragment,pages), null, fragment);
});

test('web and mobile agree on shared screens for all staff, including direct links', () => {
  for (const role of ['admin','owner','manager','sales_agent','telesales','accountant','unknown','constructor','']) {
    const me = {role}, admin = ['admin','owner'].includes(role);
    for (const [mobile, web] of Object.entries({projects:'offplan',lead:'leads',accounts:'accounts',reports:'master-report',notifications:'notifications'}))
      assert.equal(roleAllows(me, web),canOpen(role,mobile),role + ' ' + web);
    assert.equal(roleAllows(me, 'system-health'), admin);
    assert.equal(roleAllows(me, 'activity'), role === 'owner');
    assert.equal(roleAllows(me, 'rental-settings'), role === 'owner');
    assert.equal(roleAllows(me, 'targets'), admin || role === 'manager');
    for (const key of ['campaigns','ads']) {
      assert.equal(roleAllows({...me, perms:{marketing:false}}, key), false);
      assert.equal(roleAllows({...me, perms:{marketing:true}}, key), canOpen(role, 'notifications'));
    }
  }
  for (const name of pages.keys()) {
    assert.equal(roleAllows(null, name),false);
    assert.equal(roleAllows({role:'unresolved'},name),name === 'my-account',name);
  }
});

test('published migration table covers every legacy screen and its destination', () => {
  const table=readFileSync(new URL('../../docs/SAEB_SCREEN_PARITY.md',import.meta.url),'utf8');
  for(const key of views) {
    const source = key === 'lead-detail' ? '#lead-detail/sample' : '#' + key;
    const row = source + '` | `/app' + legacyDestination(source,pages);
    assert.ok(table.includes(row.replaceAll('sample',':id')+'`'), key);
  }
});

test('BARQ shared projects follow dashboard visibility and the office follows team access', () => {
  for (const role of ['admin','owner','manager','sales_agent','telesales','accountant','unknown','constructor']) {
    assert.equal(roleAllows({role}, 'virtual-office'), ['admin','owner','manager'].includes(role));
    assert.equal(roleAllows({role}, 'shared-projects'), roleAllows({role}, 'dashboard'));
  }
  assert.equal(roleAllows(null,'virtual-office'), false);
  assert.equal(roleAllows(null,'shared-projects'), false);
});
