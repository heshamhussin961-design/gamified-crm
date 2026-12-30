// @vitest-environment jsdom
import {webcrypto} from 'node:crypto';
import {cleanup,render,screen,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../src/api';
import {personaRequest} from '../src/personaRequest';
import {TeamChatReceipt} from '../src/components/TeamChatReceipt';
const actor=vi.hoisted(()=>({id:'owner-1',role:'owner',organization_id:'A'}));
vi.mock('../src/api',()=>({api:vi.fn()}));
vi.mock('../src/me',()=>({useMe:()=>({me:actor})}));
const body={persona:'yusuf',message:'review synthetic note',direct_target:'dareen',language:'ar'};
const key='persona-request:owner-1:yusuf';
const call=vi.mocked(api);
beforeEach(()=>{actor.organization_id='A';actor.role='owner';sessionStorage.clear();call.mockReset();vi.stubGlobal('crypto',webcrypto);});
afterEach(()=>{cleanup();vi.unstubAllGlobals();});

it('keeps the same direct request across a locale change without allowing retargeting',async()=>{
  call.mockRejectedValueOnce(new Error('lost')).mockResolvedValueOnce({workflow_id:'same'});
  await expect(personaRequest(actor.id,body)).rejects.toThrow('lost');
  const pending=JSON.parse(sessionStorage.getItem(key)!);
  expect(JSON.stringify(pending)).not.toContain(body.message);
  await expect(personaRequest(actor.id,{...body,direct_target:'salma'})).rejects.toThrow();
  await personaRequest(actor.id,{...body,language:'en'});
  expect(call).toHaveBeenCalledTimes(2);
  expect((call.mock.calls[1][1] as any).body.request_id).toBe(pending.request_id);
  expect(sessionStorage.getItem(key)).toBeNull();
});
it('preserves an R15 pending request even if the interface changed language',async()=>{
  const fingerprint=Buffer.from(await webcrypto.subtle.digest('SHA-256',Buffer.from(JSON.stringify(body)))).toString('hex');
  sessionStorage.setItem(key,JSON.stringify({fingerprint,request_id:'legacy'}));
  call.mockResolvedValueOnce({workflow_id:'same'});
  await personaRequest(actor.id,{...body,language:'en'});
  expect((call.mock.calls[0][1] as any).body.request_id).toBe('legacy');
});
it('does not clear a later pending request when an earlier response arrives',async()=>{
  call.mockImplementationOnce(async()=>{
    sessionStorage.setItem(key,JSON.stringify({request_id:'newer'}));
    return {workflow_id:'previous'};
  });
  await expect(personaRequest(actor.id,body)).rejects.toThrow(/سجل المهام|task history/i);
  expect(JSON.parse(sessionStorage.getItem(key)!).request_id).toBe('newer');
});
it('rejects a different receipt before rendering any result',async()=>{
  call.mockResolvedValueOnce({id:'other',status:'succeeded',result:{summary:'private draft'}});
  render(<TeamChatReceipt id="wanted"/>);
  expect(await screen.findByRole('alert')).toBeTruthy();
  expect(screen.queryByText('private draft')).toBeNull();
});
it.each(['organization_id','role','job'])('clears the receipt on a change of %s before reloading',async field=>{
  call.mockResolvedValueOnce({id:'first',created_by:actor.id,status:'succeeded',result:{summary:'old draft'}})
    .mockImplementationOnce(()=>new Promise(()=>{}));
  const view=render(<TeamChatReceipt id="first"/>);
  expect(await screen.findByText('old draft')).toBeTruthy();
  if(field==='organization_id')actor.organization_id='B';
  if(field==='role')actor.role='manager';
  view.rerender(<TeamChatReceipt id={field==='job'?'next':'first'}/>);
  expect(screen.queryByText('old draft')).toBeNull();
  await waitFor(()=>expect(call).toHaveBeenCalledTimes(2));
});
