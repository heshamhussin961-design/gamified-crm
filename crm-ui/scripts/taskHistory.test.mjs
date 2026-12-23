import {test} from 'node:test';
import assert from 'node:assert/strict';
import {groupTasks,waitingCount} from '../src/taskHistory.ts';

test('review preserves authorized feed order and excludes failed or finished tasks',()=>{
  const jobs=['needs_review','succeeded','failed','blocked','waiting','blocked'].map((status,id)=>({status,id:String(id),instruction:'Same title'}));
  const groups=groupTasks(jobs);
  assert.deepEqual(groups.all,jobs);
  assert.deepEqual(groups.review.map(j=>j.id),['0','3','5']);
  assert.deepEqual(groups.blocked.map(j=>j.id),['3','5']);
  assert.deepEqual(groups.needs_review.map(j=>j.id),['0']);
  assert.deepEqual(groupTasks([]).review,[]);
});

test('waiting steps are counted only when reported',()=>{
  assert.equal(waitingCount({}),0);
  assert.equal(waitingCount({waiting_steps:3}),3);
  assert.equal(waitingCount({steps:[{status:'waiting'},{status:'blocked'}]}),1);
  assert.equal(waitingCount({waiting_steps:0,steps:[{status:'waiting'}]}),0);
});
