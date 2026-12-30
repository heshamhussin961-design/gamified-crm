// @vitest-environment jsdom
import {afterEach,expect,it} from 'vitest';
import {cleanup,render} from '@testing-library/react';
import {Dialogue,partners} from '../src/office/Dialogue';
afterEach(cleanup);

function example(){
  const step=(step_key:string,agent:string,depends_on:string[])=>({
    step_key,agent,title:step_key,depends_on,status:'succeeded',output:{reply:step_key,partial:false}
  });
  return {status:'running',chat_origin:{agent:'yusuf',targets:['dareen']},
    steps:[step('request','yusuf',[]),step('draft','dareen',['request']),step('review','yusuf',['draft'])]};
}
it('allows 110 directed choices only for the permitted full roster',()=>{
  const ids=['barq',...partners('barq','owner')];
  expect(ids.length).toBe(11);
  for(const id of ids)expect(partners(id,'admin')).toEqual(ids.filter(x=>x!==id));
  expect(partners('barq','accountant')).toEqual(['mahmoud']);
  expect(partners('yusuf','manager')).not.toContain('mahmoud');
  expect(partners('mahmoud','manager')).toEqual([]);
  expect(partners('yusuf','unknown')).toEqual([]);
});
it('only acknowledges a complete reply to a recorded dependency',()=>{
  const task=example();
  const view=render(<Dialogue task={task}/>);
  const received=()=>view.container.querySelectorAll('[data-received=true]').length;
  expect(received()).toBe(2);
  for(const status of ['waiting','running','failed','cancelled','needs_review']){
    task.steps[1].status=status;
    view.rerender(<Dialogue task={task}/>);
    expect(received()).toBe(0);
  }
  task.steps[1].status='succeeded';task.steps[1].output.partial=true;
  view.rerender(<Dialogue task={task}/>);
  expect(received()).toBe(0);
  task.steps[1].output.partial=false;task.steps[1].depends_on=[];
  view.rerender(<Dialogue task={task}/>);
  expect(view.container.querySelector('[data-turn=draft]')?.getAttribute('data-received')).toBe('false');
});
it('keeps old and mismatched plans out of the conversation',()=>{
  const task=example();
  const view=render(<Dialogue task={{status:'queued'}}/>);
  expect(view.container.textContent).toBe('');
  task.steps[1].agent='noor';
  view.rerender(<Dialogue task={task}/>);
  expect(view.container.textContent).toBe('');
});
