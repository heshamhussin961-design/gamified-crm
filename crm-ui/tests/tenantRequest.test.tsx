// @vitest-environment jsdom
import {webcrypto} from 'node:crypto';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {api} from '../src/api';
import {workflowNotice,personaRequest,recoverPersonaRequest} from '../src/personaRequest';
vi.mock('../src/api',()=>({api:vi.fn()}));
const send=vi.mocked(api);
const user='member';
const request={persona:'yusuf',message:'fixture',direct_target:'dareen',language:'ar'};
const receipt=(n:number)=>(send.mock.calls[n][1] as any).body.request_id;
const key='persona-request:member:yusuf';
beforeEach(()=>{sessionStorage.clear();send.mockReset();vi.stubGlobal('crypto',webcrypto);});
afterEach(()=>vi.unstubAllGlobals());
it('isolates lost acknowledgements by organization and recovers the first identity',async()=>{
  send.mockRejectedValueOnce(new Error('offline')).mockResolvedValue({status:'ok'});
  await expect(personaRequest(user,request,'A')).rejects.toThrow('offline');
  await personaRequest(user,request,'B');
  expect(receipt(0)).not.toBe(receipt(1));
  await personaRequest(user,{...request,language:'en'},'A');
  expect(receipt(0)).toBe(receipt(2));
  expect(sessionStorage.length).toBe(0);
});
it('a pending request in one tenant does not block a different teammate elsewhere',async()=>{
  send.mockRejectedValueOnce(new Error('offline')).mockResolvedValue({status:'ok'});
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  await personaRequest(user,{...request,direct_target:'salma'},'B');
  await expect(personaRequest(user,{...request,direct_target:'salma'},'A')).rejects.toThrow();
  expect(send).toHaveBeenCalledTimes(2);
});
it('recovers an older unscoped reference with a scoped read and never resubmits',async()=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request)).rejects.toThrow();
  const rid=receipt(0);
  const workflow='83a90000-0000-4000-b000-000000000123';
  expect(JSON.parse(sessionStorage.getItem(key)!).request_id).toBe(rid);
  send.mockResolvedValueOnce({receipt:{actor_id:user,organization_id:'A',persona:'yusuf',request_id:rid,workflow_id:workflow,status:'running'}});
  expect(await personaRequest(user,request,'A')).toMatchObject({workflow_id:workflow,created:false});
  expect(send.mock.calls[1][0]).toBe('/api/agent/workflows?prior_request='+rid);
  expect(send.mock.calls[1][1]?.method||'GET').toBe('GET');
  expect(send).toHaveBeenCalledTimes(2);
  expect(sessionStorage.getItem(key)).toBeNull();
});
it.each(['organization_id','actor_id','persona','request_id','workflow_id','missing','offline','pre-upgrade'])('holds old request on inconclusive %s and makes no second write',async field=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request)).rejects.toThrow();
  const initial=sessionStorage.getItem(key);
  const prior={actor_id:user,organization_id:'B',persona:'yusuf',request_id:receipt(0),workflow_id:'83a90000-0000-4000-b000-000000000123'};
  if(field==='missing')send.mockRejectedValueOnce({status:404});
  else if(field==='offline')send.mockRejectedValueOnce(new Error('network'));
  else send.mockResolvedValueOnce(field==='pre-upgrade'?{workflows:[]}:{receipt:{...prior,[field]:'other'}});
  await expect(personaRequest(user,request,'B')).rejects.toThrow();
  expect(send.mock.calls[1][1]?.method||'GET').toBe('GET');
  expect(sessionStorage.getItem(key)).toBe(initial);
});

it.each(['completed','failed','missing'])('does not drop a newer receipt on late %s recovery',async mode=>{
  sessionStorage.setItem(key,JSON.stringify({request_id:'first'}));
  let finish!:()=>void;
  send.mockImplementationOnce(()=>new Promise((ok,fail)=>{
    finish=()=>mode==='missing'?fail({status:404}):ok({status:mode});
  }));
  const pending=recoverPersonaRequest(user,request.persona);
  sessionStorage.setItem(key,JSON.stringify({request_id:'second'}));
  finish();
  await pending;
  expect(JSON.parse(sessionStorage.getItem(key)!).request_id).toBe('second');
});

it('translates only confirmed system notices and preserves other replies',()=>{
  const reply='التكليف مسجل بالفعل؛ بنعرض حالته ونتيجته هنا من غير تكرار التنفيذ.';
  const stored={reply,workflow_id:'qa-1',created:false};
  expect(workflowNotice(stored,true)).toMatch(/^This task is already recorded/);
  expect(workflowNotice(stored,false)).toBe(reply);
  expect(workflowNotice({...stored,created:true},true)).toBe(reply);
  expect(workflowNotice({...stored,workflow_id:undefined},true)).toBe(reply);
  const initial={...stored,reply:'اتسجل التكليف مع دارين؛ النتيجة هتظهر هنا بعد التنفيذ.',created:true};
  expect(workflowNotice(initial,true)).toMatch(/^Task assigned/);
  expect(workflowNotice({...initial,replayed:true},true)).toMatch(/^This task is already recorded/);
  expect(workflowNotice({...initial,reply:'customer text'},true)).toBe('customer text');
  expect(stored.reply).toBe(reply);
});

it('does not drop an unscoped reference on a missing lookup',async()=>{
  send.mockRejectedValueOnce(new Error('lost')).mockRejectedValueOnce({status:404});
  await expect(personaRequest(user,request)).rejects.toThrow();
  const prior=sessionStorage.getItem(key);
  await expect(recoverPersonaRequest(user,'yusuf','B')).rejects.toMatchObject({status:404});
  expect(sessionStorage.getItem(key)).toBe(prior);
});

it.each(['timeout','leave'])('holds a late confirmation after %s and rechecks on return',async reason=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request)).rejects.toThrow();
  const pending=sessionStorage.getItem(key);
  const rid=receipt(0);
  const proof={receipt:{actor_id:user,organization_id:'A',persona:'yusuf',request_id:rid,
    workflow_id:'83a90000-0000-4000-b000-000000000234',status:'running'}};
  let finish!:(data:any)=>void;
  let starting!:()=>void;
  const started=new Promise<void>(r=>{starting=r;});
  send.mockImplementationOnce(()=>new Promise(resolve=>{finish=resolve;starting();}));
  vi.useFakeTimers({toFake:['setTimeout','clearTimeout']});
  try{
    const read=personaRequest(user,{...request,language:'en'},'A');
    const outcome=read.then(()=>false,()=>true);
    await started;
    const signal=send.mock.calls[1][1]?.signal;
    if(reason==='leave')window.dispatchEvent(new Event('pagehide'));
    else await vi.advanceTimersByTimeAsync(10000);
    finish(proof);
    expect(await outcome).toBe(true);
    expect(signal?.aborted).toBe(true);
    expect(sessionStorage.getItem(key)).toBe(pending);
    send.mockResolvedValueOnce(proof);
    await expect(personaRequest(user,request,'A')).resolves.toMatchObject({workflow_id:proof.receipt.workflow_id});
    expect(send.mock.calls.slice(1).map(x=>x[1]?.method??'GET')).toEqual(['GET','GET']);
    expect(sessionStorage.getItem(key)).toBeNull();
    await vi.advanceTimersByTimeAsync(10001);
    expect(send.mock.calls[2][1]?.signal?.aborted).toBe(false);
    expect(vi.getTimerCount()).toBe(0);
  }finally{vi.useRealTimers();}
});
it('does not discard a different receipt when a second reader finishes late',async()=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request)).rejects.toThrow();
  const rid=receipt(0);
  const other=JSON.stringify({request_id:crypto.randomUUID(),fingerprint:'other'});
  send.mockImplementationOnce(async()=>{
    sessionStorage.setItem(key,other);
    return {receipt:{organization_id:'A',actor_id:user,request_id:rid,persona:'yusuf',
      workflow_id:'83a90000-0000-4000-b000-000000000234',status:'queued'}};
  });
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  expect(sessionStorage.getItem(key)).toBe(other);
  expect(send).toHaveBeenCalledTimes(2);
});

// A BFCache transition can happen even before the fingerprint resolves.
it('keeps a prior receipt when the page leaves during the first await and resumes',async()=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request)).rejects.toThrow();
  const pending=sessionStorage.getItem(key);
  const rid=receipt(0);
  const proof={receipt:{actor_id:user,organization_id:'A',persona:'yusuf',request_id:rid,
    workflow_id:'83a90000-0000-4000-b000-000000000234',status:'done'}};
  send.mockResolvedValue(proof);
  const checking=personaRequest(user,request,'A');
  window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}));
  window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
  await expect(checking).rejects.toThrow();
  expect(sessionStorage.getItem(key)).toBe(pending);
  expect(send).toHaveBeenCalledTimes(1);
  await expect(personaRequest(user,request,'A')).resolves.toMatchObject({workflow_id:proof.receipt.workflow_id});
  expect(send).toHaveBeenCalledTimes(2);
  expect(sessionStorage.getItem(key)).toBeNull();
});

it('retains the old organization reference across a profile reset while reading',async()=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request)).rejects.toThrow();
  const rid=receipt(0), pending=sessionStorage.getItem(key);
  send.mockImplementationOnce(async()=>{
    window.dispatchEvent(new Event('barq:profile-reset'));
    return {receipt:{actor_id:user,organization_id:'A',persona:'yusuf',request_id:rid,
      workflow_id:'83a90000-0000-4000-b000-000000000234',status:'done'}};
  });
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  expect(sessionStorage.getItem(key)).toBe(pending);
  expect(send.mock.calls[1][1]?.signal?.aborted).toBe(true);
});
it('does not create a fresh task when profile changes before the fingerprint resolves',async()=>{
  send.mockResolvedValueOnce({created:true});
  const pending=personaRequest(user,request,'A');
  window.dispatchEvent(new Event('barq:profile-reset'));
  await expect(pending).rejects.toThrow();
  expect(send).not.toHaveBeenCalled();
  expect(sessionStorage.length).toBe(0);
});
it('does not consume a delayed POST acknowledgment in another profile',async()=>{
  send.mockImplementationOnce(async()=>{
    window.dispatchEvent(new Event('barq:profile-reset'));
    return {workflow_id:'83a90000-0000-4000-b000-000000000234',created:true};
  });
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  expect(send).toHaveBeenCalledTimes(1);
  expect(JSON.parse(sessionStorage.getItem('persona-request-v2:'+JSON.stringify([user,'A','yusuf']))!).request_id).toBe(receipt(0));
});

it.each(['completed','missing'])('retains a pending reference after a profile change during automatic %s recovery',async mode=>{
  send.mockRejectedValueOnce(new Error('lost'));
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  const slot='persona-request-v2:'+JSON.stringify([user,'A','yusuf']);
  const pending=sessionStorage.getItem(slot);
  expect(pending).not.toBeNull();
  send.mockImplementationOnce(async()=>{
    window.dispatchEvent(new Event('barq:profile-reset'));
    if(mode==='missing')throw {status:404};
    return {status:mode};
  });
  await expect(recoverPersonaRequest(user,'yusuf','A')).rejects.toThrow();
  expect(sessionStorage.getItem(slot)).toBe(pending);
  expect(send.mock.calls[1][1]?.signal?.aborted).toBe(true);
});

const slotA='persona-request-v2:'+JSON.stringify([user,'A','yusuf']);
const slotB='persona-request-v2:'+JSON.stringify([user,'B','yusuf']);
const newer={request_id:'7b813396-7354-4bb4-8abd-99134abe704f',fingerprint:'other-task'};
it('does not surface a stale task after a newer request occupies the same slot',async()=>{
  send.mockImplementationOnce(async()=>{
    sessionStorage.setItem(slotA,JSON.stringify(newer));
    return {created:true,workflow_id:'31d0d660-d636-45c9-a796-b15c35c743d7',reply:'delayed'};
  });
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  expect(JSON.parse(sessionStorage.getItem(slotA)!)).toEqual(newer);
  expect(send).toHaveBeenCalledTimes(1);
});
it('ignores a late ACK on history return while the next organization keeps its own request',async()=>{
  send.mockImplementationOnce(async()=>{
    window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}));
    window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
    await expect(personaRequest(user,{...request,message:'second request'},'B')).rejects.toThrow('offline');
    return {status:'completed',reply:'late'};
  }).mockRejectedValueOnce(new Error('offline'));
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  expect(JSON.parse(sessionStorage.getItem(slotA)!).request_id).toBe(receipt(0));
  expect(JSON.parse(sessionStorage.getItem(slotB)!).request_id).toBe(receipt(1));
  expect(receipt(0)).not.toBe(receipt(1));
  expect(send).toHaveBeenCalledTimes(2);
});
it('allows a valid result if only a different organization has a new receipt',async()=>{
  send.mockImplementationOnce(async()=>{
    sessionStorage.setItem(slotB,JSON.stringify(newer));
    return {created:true,reply:'correct'};
  });
  expect((await personaRequest(user,request,'A')).reply).toBe('correct');
  expect(sessionStorage.getItem(slotA)).toBeNull();
  expect(JSON.parse(sessionStorage.getItem(slotB)!)).toEqual(newer);
});

it.each(['completed','failed','pending','missing'])('ignores a superseded auto-recovery returning %s',async status=>{
  send.mockRejectedValueOnce(new Error('offline'));
  await expect(personaRequest(user,request,'A')).rejects.toThrow();
  send.mockImplementationOnce(async()=>{
    sessionStorage.setItem(slotA,JSON.stringify(newer));
    if(status==='missing')throw {status:404};
    return {status,reply:'late'};
  });
  await expect(recoverPersonaRequest(user,'yusuf','A')).resolves.toBeNull();
  expect(JSON.parse(sessionStorage.getItem(slotA)!)).toEqual(newer);
  expect(send).toHaveBeenCalledTimes(2);
  expect(send.mock.calls[1][0]).toBe('/api/agent/chat-requests/'+receipt(0));
});
