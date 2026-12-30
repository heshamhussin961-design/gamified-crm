// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router';
import {api} from '../src/api';
import {Panel} from '../src/office/Panel';
import {personaRequest} from '../src/personaRequest';
import {t} from '../src/i18n';
import type {Member} from '../src/office/types';

vi.mock('../src/personaRequest',()=>({personaRequest:vi.fn()}));
vi.mock('../src/api',()=>({api:vi.fn()}));
vi.mock('../src/me',()=>({useMe:()=>({me:{id:'boss',role:'manager'}}),roleAllows:()=>true}));
const member:Member={id:'a:salma',ref:'salma',name:'Salma',kind:'agent',role:'research',room:'sales',state:'working',workflowId:'other',workflowStatus:'running'};
const view=(stale=false)=><MemoryRouter><Panel m={member} stale={stale} close={vi.fn()} refresh={vi.fn()} focus={vi.fn()}/></MemoryRouter>;
const get=vi.mocked(api), send=vi.mocked(personaRequest);
async function assign(id:string){
  send.mockResolvedValueOnce({reply:'Accepted',workflow_id:id});
  fireEvent.change(screen.getByRole('textbox'),{target:{value:'My handoff '+id}});
  await act(async()=>{fireEvent.click(screen.getByLabelText(t('إرسال للإيجنت')));});
}
beforeEach(()=>{vi.resetAllMocks();vi.useFakeTimers();});
afterEach(()=>{cleanup();vi.useRealTimers();vi.restoreAllMocks();});

it('follows exactly the handoff receipt, stops on completion and never writes through the tracker',async()=>{
  get.mockResolvedValueOnce({id:'mine',status:'queued',steps:[]})
    .mockResolvedValueOnce({id:'mine',status:'succeeded',steps:[{title:'Review',status:'succeeded',output:{reply:'Saved report'}}]});
  render(view());await assign('mine');
  expect(screen.getByText(t('في الانتظار'))).toBeTruthy();
  await act(async()=>{await vi.advanceTimersByTimeAsync(8000);});
  expect(screen.getByText('Saved report')).toBeTruthy();
  await act(async()=>{await vi.advanceTimersByTimeAsync(32000);});
  expect(get.mock.calls).toEqual([['/api/agent/workflows/mine',{dedupe:false}],['/api/agent/workflows/mine',{dedupe:false}]]);
  expect(send).toHaveBeenCalledTimes(1);
});
it('switches from a roster task to an exact reply and ignores the late result',async()=>{
  let finish!:(data:unknown)=>void;
  get.mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;}))
    .mockResolvedValueOnce({id:'mine',status:'running',steps:[]});
  const {rerender}=render(view());
  fireEvent.click(screen.getByText(t('عرض نتيجة المهمة')));
  await assign('mine');
  await act(async()=>{finish({id:'other',status:'succeeded',result:{summary:'Wrong result'}});});
  expect(screen.queryByText('Wrong result')).toBeNull();
  expect(screen.getByText(t('قيد التنفيذ'))).toBeTruthy();
  rerender(view(true));
  await act(async()=>{await vi.advanceTimersByTimeAsync(16000);});
  expect(get.mock.calls).toEqual([['/api/agent/workflows/other',{dedupe:false}],['/api/agent/workflows/mine',{dedupe:false}]]);
});
it('rejects mismatched results and retries a read without resending the chat',async()=>{
  get.mockResolvedValueOnce({id:'other',status:'succeeded',result:{summary:'Wrong result'}})
    .mockResolvedValueOnce({id:'mine',status:'succeeded',result:{summary:'Complete'}});
  render(view());await assign('mine');
  expect(screen.queryByText('Wrong result')).toBeNull();
  expect(screen.getByText(t('تعذّر تحميل تفاصيل المهمة'))).toBeTruthy();
  await act(async()=>{fireEvent.click(screen.getByText(t('إعادة المحاولة')));});
  expect(screen.getByText('Complete')).toBeTruthy();
  expect(send).toHaveBeenCalledTimes(1);
});
it('pauses while hidden, refreshes on return and stops polling when closed',async()=>{
  const hidden=vi.spyOn(document,'hidden','get').mockReturnValue(false);
  get.mockResolvedValue({id:'other',status:'planning',steps:[]});
  render(view());await act(async()=>{fireEvent.click(screen.getByText(t('عرض نتيجة المهمة')));});
  hidden.mockReturnValue(true);
  await act(async()=>{document.dispatchEvent(new Event('visibilitychange'));await vi.advanceTimersByTimeAsync(24000);});
  expect(get).toHaveBeenCalledTimes(1);
  hidden.mockReturnValue(false);
  await act(async()=>{document.dispatchEvent(new Event('visibilitychange'));});
  expect(get).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByText(t('إغلاق')));
  await act(async()=>{await vi.advanceTimersByTimeAsync(24000);});
  expect(get).toHaveBeenCalledTimes(2);
});
it('can reopen an earlier handoff by its exact receipt and closes the old subscription',async()=>{
  get.mockResolvedValueOnce({id:'first',status:'queued'})
    .mockResolvedValueOnce({id:'second',status:'queued'})
    .mockResolvedValueOnce({id:'first',status:'succeeded',result:{summary:'First delivery'}});
  render(view());await assign('first');await assign('second');
  await act(async()=>{fireEvent.click(screen.getByText(t('متابعة هذه المهمة')));});
  expect(screen.getByText('First delivery')).toBeTruthy();
  await act(async()=>{await vi.advanceTimersByTimeAsync(16000);});
  expect(get.mock.calls).toEqual([['/api/agent/workflows/first',{dedupe:false}],['/api/agent/workflows/second',{dedupe:false}],['/api/agent/workflows/first',{dedupe:false}]]);
  expect(send).toHaveBeenCalledTimes(2);
});
it('removes the prior result when a later read loses access',async()=>{
  get.mockResolvedValueOnce({id:'mine',status:'running',result:{summary:'Draft result'}})
    .mockRejectedValueOnce({status:403});
  render(view());await assign('mine');
  expect(screen.getByText('Draft result')).toBeTruthy();
  await act(async()=>{await vi.advanceTimersByTimeAsync(24000);});
  expect(screen.queryByText('Draft result')).toBeNull();
  expect(screen.getByText(t('تعذّر تحميل تفاصيل المهمة'))).toBeTruthy();
  expect(get).toHaveBeenCalledTimes(2);
});
