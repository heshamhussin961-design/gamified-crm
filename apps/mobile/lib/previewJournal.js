// Loopback synthetic lab only. No credentials are written to disk.
import React, {useEffect, useRef, useState} from 'react';
import {AppState, Pressable, Text, TextInput, ScrollView, View} from 'react-native';

const {receiptDraft}=require('./receiptDraft');
const storage=require('./draftAdapter');
const product = 'estate';
const base = 'https://127.0.0.1:47382/lab/' + product + '/';
const options = {credentials:'omit',redirect:'error'};

// SecureStore and some transports can finish after cancellation. Bound the wait,
// leave native writes serialized, and reconcile against the server on refresh.
async function untilAbort(task,signal) {
  let cancel;
  const stopped=new Promise((_,reject)=>{
    cancel=()=>reject(Error('Lab operation cancelled'));
    signal.addEventListener('abort',cancel);
    if(signal.aborted) cancel();
  });
  try { return await Promise.race([task,stopped]); }
  finally { signal.removeEventListener('abort',cancel); }
}

export function usePreviewJournal() {
  const [snapshot, setSnapshot] = useState(null);
  const [status, renderStatus] = useState('signedOut');
  const current = useRef(null);
  const active = useRef(null);
  const token = useRef(null);
  const expiry = useRef(null);

  const [draft, setDraft] = useState(null);
  const [receiptStep,setReceiptStep] = useState(null);
  // A native press may have been queued before a background read failed.
  // Guard it with the current state even when the server revision did not change.
  const warning = useRef(false);
  // A 204 can validate the same server snapshot after a local delete timed out.
  // Invalidate decisions from before the uncertainty, even after the next poll.
  const review = useRef(0);
  const reviewVersion = review.current;
  function setStatus(next) {
    // A reconnect may answer 204 without replacing the snapshot. Old decisions
    // must still expire if connectivity failed while the user was reviewing.
    if (['reconnecting','offline','stale','invalid'].includes(next)) review.current++;
    renderStatus(next);
  }
  const [storageWarning, renderStorageWarning] = useState(false);
  function setStorageWarning(value) {
    if (value && !warning.current) review.current++;
    warning.current = value;
    renderStorageWarning(value);
  }

  async function discardDraft() {
    // A confirmation opened in another session must never consume this operator's draft.
    if (status !== 'ready' || storageWarning || warning.current || reviewVersion !== review.current) return false;
    if (!storage || !draft || !token.current || active.current || current.current !== snapshot) return false;
    const request=new AbortController();
    active.current=request;
    const timer=setTimeout(()=>request.abort(),6500);
    try {
      await untilAbort(receiptDraft(product,token.current,storage).clear(draft,request.signal),request.signal);
      if (active.current!==request) return false;
      review.current++;
      setDraft(null);
      setStorageWarning(false);
      return true;
    } catch {
      if (active.current===request) setStorageWarning(true);
      return false;
    } finally {
      clearTimeout(timer);
      if (active.current===request) active.current=null;
    }
  }

  function logout(reason = 'signedOut') {
    active.current?.abort();
    active.current = null;
    clearTimeout(expiry.current);
    const last = token.current;
    token.current = null;
    current.current = null;
    setDraft(null);setReceiptStep(null);setStorageWarning(false);
    setSnapshot(null);
    setStatus(reason);
    if (last && reason === 'signedOut') {
      fetch(base+'logout', {...options,method:'POST',body:'{}',
        headers:{Authorization:'Bearer '+last.token,'Content-Type':'application/json'}}).catch(()=>{});
    }
  }

  async function transfer(action, silent = false, code = null) {
    const previous = current.current;
    if (silent && (!previous || previous !== snapshot)) return false;
    if (action && (status !== 'ready' || previous !== snapshot || !previous)) return false;
    if (action?.op==='collect' && (storageWarning || warning.current || reviewVersion !== review.current)) return false;
    if (active.current?.silent && !silent) active.current.abort();
    else if (active.current) return false;
    const request = new AbortController();
    request.silent = silent;
    active.current = request;
    const timer = setTimeout(() => request.abort(), 6500);
    if (!silent) setStatus(action ? 'saving' : 'loading');
    const init = {...options,signal:request.signal};
    const wait = task=>untilAbort(task,request.signal);
    try {
      if (code !== null) {
        const auth = await wait(fetch(base+'session',{...init,method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify({code})}));
        if (request !== active.current) return false;
        if (!auth.ok) {
          setStatus(auth.status === 429 ? 'limited' : auth.status === 401 ? 'denied' : 'offline');
          return false;
        }
        const login = await wait(auth.json());
        if (request !== active.current) return false;
        if (!login?.token || !['A','B'].includes(login.workspace) || ![login.workspace+'1',login.workspace+'2'].includes(login.operator)) return logout('denied');
        if (login.ttl!==3600) return logout('denied');
        clearTimeout(expiry.current);
        token.current = login;
        expiry.current=setTimeout(()=>{
          // A timer queued for a previous login has no authority over a new one.
          if (token.current===login) logout('expired');
        },login.ttl*1000);
      }
      if (!token.current) return false;
      const headers = {Authorization:'Bearer '+token.current.token};
      if (silent) headers['X-Lab-Revision'] = String(previous.revision);
      if (action) {
        headers['Idempotency-Key'] = previous.nextAction;
        headers['Content-Type'] = 'application/json';
      }
      if (action?.op==='collect') {
        setReceiptStep({...action,stage:storage?'storing':'standalone'});
      }
      if (action?.op==='collect' && storage) {
        try {
          const saved=await wait(receiptDraft(product,token.current,storage).save(action, previous.customers));
          if (request !== active.current) return false;
          setDraft(saved);
          setReceiptStep({...saved,stage:'sending'});
          setStorageWarning(false);
        } catch {
          if (request === active.current) {setStorageWarning(true);setStatus('draftUnavailable');}
          return false;
        }
      }
      const response = await wait(fetch(base+'follow-ups', {
        ...init,headers,method:action?'POST':'GET',
        ...(action ? {body:JSON.stringify({...action,revision:previous.revision})} : {}),
      }));
      if (request !== active.current) return false;
      if (response.status === 401) return logout('expired');
      // A 204 confirms only the server revision. A peer window may have saved or
      // removed a local receipt, or a storage error may have cleared since last poll.
      const unchanged = silent && response.status === 204;
      if (!response.ok) {
        setStatus(response.status === 409 ? 'stale' : response.status === 422 ? 'invalid' : previous && !action ? 'reconnecting' : 'offline');
        return false;
      }
      const next = unchanged ? previous : await wait(response.json());
      if (request !== active.current) return false;
      if (next?.app !== product || next.workspace !== token.current.workspace || next.operator !== token.current.operator ||
          !Number.isSafeInteger(next.revision) || next.revision < (previous?.revision ?? 0) ||
          !/^[a-f0-9]{32}$/.test(next.nextAction) ||
          (next.customers != null && !Array.isArray(next.customers)) ||
          (action && next.revision !== previous.revision + 1) || !Array.isArray(next.data)) {
        setStatus('invalid');
        return false;
      }
      if (storage) {
        try {
          const pending=await wait(receiptDraft(product,token.current,storage).reconcile(next.customers ?? [],request.signal));
          if (request !== active.current) return false;
          setDraft(pending);
          setStorageWarning(false);
        } catch {
          if (request !== active.current) return false;
          setStorageWarning(true);
        }
      }
      current.current = next;
      setSnapshot(next);
      setStatus('ready');
      return true;
    } catch {
      if (active.current === request) setStatus(previous && !action ? 'reconnecting' : 'offline');
      return false;
    } finally {
      clearTimeout(timer);
      if (request === active.current) {
        if (action?.op==='collect') setReceiptStep(null);
        active.current = null;
      }
    }
  }
  useEffect(() => () => { clearTimeout(expiry.current); active.current?.abort(); active.current = null; }, []);
  useEffect(() => {
    if (status !== 'ready' && status !== 'reconnecting') return;
    const timer = setInterval(() => {
      if (!AppState.currentState || AppState.currentState === 'active') transfer(null,true);
    }, status==='reconnecting'?3000:5000);
    return () => clearInterval(timer);
  }, [snapshot,status]);
  return {
    draft, discardDraft, storageWarning, reviewVersion, receiptStep,
    data:snapshot?.data, customers:snapshot?.customers ?? [], status, ready:status === 'ready',
    workspace:snapshot?.workspace, operator:snapshot?.operator, login:code=>transfer(null,false,code), logout:()=>logout(),
    save:action=>transfer(action), refresh:() => transfer(null),
  };
}

export function LabGate({journal,ar,dark,switchLanguage,children}) {
  const [entry,setEntry]=useState('');
  const t=(a,e)=>ar?a:e;
  const color=dark?'#ecf4fc':'#142841';
  const blue=dark?'#91c8ff':'#1954b8';
  const textAlign=ar?'right':'left';
  const body={color,textAlign,fontSize:15,lineHeight:23};
  const row={flexDirection:ar?'row-reverse':'row',alignItems:'center',gap:12};
  const link=(label,press)=><Pressable onPress={press} accessibilityRole="button"
    style={{minHeight:44,minWidth:44,alignItems:'center',justifyContent:'center'}}>
    <Text style={{color:blue,fontWeight:'700'}}>{label}</Text>
  </Pressable>;
  if (journal.workspace) return <>
    <View style={{...row,paddingHorizontal:18,backgroundColor:dark?'#1d3048':'#d1dfef'}}>
      <Text style={{...body,fontWeight:'600',fontSize:13,flex:1}}>
        {t('المستخدم','Operator')} · {journal.operator}
      </Text>
      {link(t('تحديث','Refresh'),journal.refresh)}
      {link(t('خروج','Sign out'),journal.logout)}
    </View>
    {children}
  </>;
  const messages={
    denied:t('راجع رمز المستخدم في نافذة التشغيل.','Check your code in the launcher.'),
    expired:t('انتهت الجلسة. ادخل بالرمز الحالي.','Session ended. Use your current code.'),
    limited:t('انتظر دقيقة ثم جرّب مجددًا.','Wait a minute and try again.'),
    offline:t('تأكد إن الخدمة المحلية شغالة.','Check the local preview service.'),
    invalid:t('تعذّر فتح بيانات التجربة.','Unable to load this workspace.'),
  };
  const busy=journal.status==='loading';
  function submit(){
    if(!entry.trim() || busy) return;
    journal.login(entry.trim());
    setEntry('');
  }
  return <ScrollView keyboardShouldPersistTaps="handled"
    contentContainerStyle={{flexGrow:1,justifyContent:'center',padding:18}}>
    <View style={{width:'100%',maxWidth:470,alignSelf:'center',gap:16,padding:22,
      backgroundColor:dark?'#20324a':'#edf2f9',borderRadius:24}}>
      <View style={row}>
        <Text style={{fontSize:15,fontWeight:'800',color:blue,textAlign,flex:1}}>BARQ360 / LAB</Text>
        {link(t('English','عربي'),switchLanguage)}
      </View>
      <Text style={{fontSize:26,textAlign,fontWeight:'800',color}}>
        {product==='company'?t('إدارة الشركة','Company CRM'):t('إدارة العقارات','Real Estate')}
      </Text>
      <Text style={body}>{t('استخدم رمزك الشخصي من نافذة التشغيل. لكل مساحة A أو B مستخدمان تجريبيان.',
        'Enter your own code from the launcher. Each test space has two operators.')}</Text>
      <TextInput secureTextEntry autoCapitalize="none" autoCorrect={false} autoComplete="off"
        accessibilityLabel={t('رمز المختبر','Lab code')} placeholder={t('رمز المختبر','Lab code')}
        placeholderTextColor={dark?'#c6d3e7':'#506278'} value={entry} onChangeText={setEntry}
        onSubmitEditing={submit} editable={!busy}
        style={{color,textAlign,fontSize:17,padding:14,minHeight:52,borderColor:blue,borderWidth:1,borderRadius:14}}/>
      {messages[journal.status] && <Text accessibilityLiveRegion="polite" style={body}>{messages[journal.status]}</Text>}
      <Pressable accessibilityRole="button" onPress={submit} disabled={!entry.trim() || busy}
        style={{padding:15,borderRadius:14,backgroundColor:busy?'#355582':'#1759c9'}}>
        <Text style={{textAlign:'center',color:'#fff',fontWeight:'700'}}>{busy?t('جارٍ الدخول…','Connecting…'):t('دخول المختبر','Enter lab')}</Text>
      </Pressable>
    </View>
  </ScrollView>;
}

export function JournalStatus({journal, ar, ink, accent}) {
  const labels = {
    reconnecting: ['الاتصال متوقف. هنحاول قراءة آخر نسخة تلقائيًا.', 'Connection lost. Retrying reads automatically.'],
    ready: ['المتابعات محفوظة على الكمبيوتر التجريبي', 'Follow-ups saved on the test computer'],
    loading: ['جارٍ تحميل المتابعات…', 'Loading follow-ups…'],
    saving: journal.receiptStep
      ? ['جارٍ تسجيل الإيصال. انتظر التأكيد.', 'Recording receipt. Wait for confirmation.']
      : ['جارٍ حفظ المتابعة…', 'Saving follow-up…'],
    draftUnavailable: ['تعذّر حفظ المسودة. لم يُرسَل الإيصال. حدّث السجل وراجع المسودة.', 'Draft save unconfirmed. Receipt not sent. Refresh and review the draft.'],
    stale: ['تغيّرت المتابعات في نافذة تانية. حدّث قبل الحفظ.', 'Another window saved changes. Refresh first.'],
    invalid: ['تعذّر تأكيد البيانات. راجع الموعد وحدّث المتابعات.', 'Could not verify data. Check the date and refresh.'],
    offline: ['تعذّر تأكيد الحفظ. شغّل المعاينة المحلية وحدّث المتابعات.', 'Storage unavailable. Start the local preview and refresh.'],
  };
  const problem = !['ready','loading','saving'].includes(journal.status);
  return <View style={{gap:4}}>
    <Text accessibilityLiveRegion="polite" style={{fontSize:13,color:ink,textAlign:ar?'right':'left'}}>
      {labels[journal.status][ar?0:1]}
    </Text>
    {problem && <Pressable accessibilityRole="button" onPress={journal.refresh}
      style={{minHeight:46,justifyContent:'center'}}>
      <Text style={{fontWeight:'700',color:accent,textAlign:ar?'right':'left'}}>
        {ar?'تحديث المتابعات':'Refresh follow-ups'}
      </Text>
    </Pressable>}
  </View>;
}
