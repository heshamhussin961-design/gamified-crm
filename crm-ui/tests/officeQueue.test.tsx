// @vitest-environment jsdom
import {afterEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {api} from '../src/api';
import {t} from '../src/i18n';
import {TaskProgress,useTaskProgress} from '../src/office/TaskProgress';

vi.mock('../src/api',()=>({api:vi.fn()}));
const request=vi.mocked(api);
const retry=vi.fn();
const queue={held:false,urgent:false,can_manage:true};
const id='work 7';
function show(state:typeof queue|undefined,status='queued',receipt=id){
  return <TaskProgress generation={0} failed={false} retry={retry} task={{id:receipt,status,queue:state}}/>;
}
afterEach(()=>{cleanup();vi.resetAllMocks();});

it('leaves older receipts and tasks past the queue unchanged',()=>{
  const view=render(show(undefined));
  expect(screen.queryByRole('button')).toBeNull();
  for(const status of ['planning','waiting','running','succeeded','failed']){
    view.rerender(show(queue,status));
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByText(t('أولوية عادية'))).toBeNull();
  }
  expect(request).not.toHaveBeenCalled();
});

it('shows both flags without modifying the queue for a reader',()=>{
  render(show({...queue,held:true,urgent:true,can_manage:false}));
  expect(screen.getByText(t('معلّقة مؤقتًا'))).toBeTruthy();
  expect(screen.getByText(t('أولوية عاجلة'))).toBeTruthy();
  expect(screen.queryByRole('button')).toBeNull();
  expect(request).not.toHaveBeenCalled();
});

it.each([
  ['hold','تأجيل التنفيذ مؤقتًا',false,false,true,false],
  ['resume','استئناف التنفيذ',true,true,false,true],
  ['urgent','رفع الأولوية',true,false,true,true],
  ['normal','إعادة الأولوية العادية',false,true,false,false],
] as const)('sends %s once for this receipt and reloads on confirmation',async(action,button,held,urgent,nextHeld,nextUrgent)=>{
  let finish!:(reply:unknown)=>void;
  request.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));
  render(show({...queue,held,urgent}));
  const control=screen.getByRole('button',{name:t(button)});
  fireEvent.click(control);
  fireEvent.click(control);
  expect(screen.getAllByRole('button').every(b=>(b as HTMLButtonElement).disabled)).toBe(true);
  expect(request.mock.calls).toEqual([['/api/agent/workflows/work%207/queue',{method:'POST',body:{action}}]]);
  expect(retry).not.toHaveBeenCalled();
  await act(async()=>finish({id,queue:{...queue,held:nextHeld,urgent:nextUrgent}}));
  expect(retry).toHaveBeenCalledTimes(1);
});

it.each(['network','wrong-id','unchanged','incomplete'])('does not replay %s and offers a read only',async(reason)=>{
  if(reason==='network')request.mockRejectedValueOnce(new Error('simulated'));
  else request.mockResolvedValueOnce({
    id:reason==='wrong-id'?'other':id,
    queue:reason==='incomplete'?{held:true}:{...queue,held:reason!=='unchanged'},
  });
  render(show(queue));
  await act(async()=>fireEvent.click(screen.getByRole('button',{name:t('تأجيل التنفيذ مؤقتًا')})));
  expect(screen.getByRole('alert')).toBeTruthy();
  expect(retry).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:t('تحديث تفاصيل المهمة')}));
  expect(retry).toHaveBeenCalledTimes(1);
  expect(request).toHaveBeenCalledTimes(1);
});

it('ignores a late queue confirmation after changing receipts',async()=>{
  let finish!:(reply:unknown)=>void;
  request.mockReturnValueOnce(new Promise(resolve=>{finish=resolve;}));
  const view=render(show(queue));
  fireEvent.click(screen.getByRole('button',{name:t('رفع الأولوية')}));
  view.rerender(show(queue,'queued','new-task'));
  await act(async()=>finish({id,queue:{...queue,urgent:true}}));
  expect(retry).not.toHaveBeenCalled();
  expect(screen.getByText(t('أولوية عادية'))).toBeTruthy();
});

function Receipt(){
  const progress=useTaskProgress(id);
  return <TaskProgress {...progress}/>;
}

it.each(['success','uncertain'])('unlocks the next action after an immediate %s refetch',async(mode)=>{
  const held={...queue,held:true};
  request.mockResolvedValueOnce({id,status:'queued',queue});
  if(mode==='success')request.mockResolvedValueOnce({id,queue:held});
  else request.mockRejectedValueOnce(new Error('simulated'));
  request.mockResolvedValueOnce({id,status:'queued',queue:held});
  render(<Receipt/>);
  const hold=await screen.findByRole('button',{name:t('تأجيل التنفيذ مؤقتًا')});
  await act(async()=>{fireEvent.click(hold);});
  if(mode==='uncertain'){
    await act(async()=>{fireEvent.click(screen.getByRole('button',{name:t('تحديث تفاصيل المهمة')}));});
  }
  const resume=screen.getByRole('button',{name:t('استئناف التنفيذ')}) as HTMLButtonElement;
  expect(resume.disabled).toBe(false);
  expect(request.mock.calls.map(([url,opts])=>[url,opts?.method||'GET'])).toEqual([
    ['/api/agent/workflows/work%207','GET'],
    ['/api/agent/workflows/work%207/queue','POST'],
    ['/api/agent/workflows/work%207','GET'],
  ]);
});
