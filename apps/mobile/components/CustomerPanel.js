import React, {useRef, useState} from 'react';
import {Pressable, Text, TextInput, View} from 'react-native';

// Amounts cross the lab API only as whole fils. Reject overflow and silent rounding.
export function amountInFils(value) {
  const s=value.trim().replace(/[٠-٩]/g,ch=>String(ch.charCodeAt(0)-1632)).replace('٫','.');
  if(!/^\d{1,10}(\.\d{1,2})?$/.test(s)) return null;
  const [whole, fraction='']=s.split('.');
  const result=Number(whole)*100+Number(fraction.padEnd(2,'0'));
  return result > 0 ? result : null;
}

const validReference=value=>/^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$/.test(value);
const validReceipt=value=>/^[A-Za-z0-9][A-Za-z0-9._/-]{2,63}$/.test(value);
const money=fils=>(fils/100).toFixed(2)+' AED';

// Only confirmed, reconciled lab snapshots may offer another receipt or delivery.
function balanceFor(c) {
  if(!Number.isSafeInteger(c.amountMinor)||c.amountMinor<=0||!Number.isSafeInteger(c.paidMinor)||
      c.paidMinor<0||c.paidMinor>c.amountMinor||!Array.isArray(c.payments)) return null;
  let sum=0;
  const seen=new Set();
  for(const p of c.payments){
    if(!Number.isSafeInteger(p?.amountMinor)||p.amountMinor<=0||typeof p.reference!=='string'||
        (!validReceipt(p.reference)&&!validReference(p.reference))||seen.has(p.reference.toUpperCase())||!Number.isSafeInteger(p.at)) return null;
    seen.add(p.reference.toUpperCase());
    sum+=p.amountMinor;
  }
  return sum===c.paidMinor?c.amountMinor-sum:null;
}

export default function CustomerPanel({journal, ar, colors, onStart, history}) {
  // Async acknowledgements only own the edit they submitted, never a later input or card.
  const changes=useRef({card:0,fields:0,lead:0});
  const editLead=set=>value=>{changes.current.lead++;set(value);};
  const [name, setName]=useState('');
  const [reference, setReference]=useState('');
  const [campaign,setCampaign]=useState('');
  const [confirmDiscard,setConfirmDiscard]=useState(null);
  const [confirmRestore,setConfirmRestore]=useState(null);
  const [receipt,setReceipt]=useState({reference:'',amount:''});
  const {reference:receiptRef,amount:receiptAmount}=receipt;
  const setReceiptRef=reference=>setReceipt(old=>({...old,reference}));
  const setReceiptAmount=amount=>setReceipt(old=>({...old,amount}));
  // A late success must not clear new edits, even when just one field changed.
  const clearSubmitted=()=>setReceipt(old=>old===receipt ? {reference:'',amount:''} : old);
  const draft=journal.draft;
  const draftKey=draft && JSON.stringify([journal.workspace,journal.operator,draft.customerId,
    draft.customerRef,draft.reference,draft.amountMinor]);
  const reviewVersion=journal.reviewVersion;
  const latestReview=useRef(null);
  latestReview.current={version:journal.reviewVersion,key:draftKey,ready:journal.ready};
  const matchesFields=item=>!!item && item.reference===receiptRef.trim().toUpperCase()
    && item.amountMinor===amountInFils(receiptAmount);
  const [receiptLimit,setReceiptLimit]=useState(4);
  const [query, setQuery]=useState('');
  const [editing, setEditing]=useState(null);
  const [originalName,setOriginalName]=useState('');
  const [value, setValue]=useState('');
  const [amount, setAmount]=useState('');
  const [message, setMessage]=useState('');
  const [dealsOnly,setDealsOnly]=useState(false);
  const [limit,setLimit]=useState(12);
  const [archived, setArchived]=useState(false);
  const [adding, setAdding]=useState(false);
  const t=(a,b)=>ar?a:b;
  const align=t('right','left');
  const ink={color:colors.text,textAlign:align,fontSize:16};
  const sub={...ink,fontSize:14,color:colors.sub};
  const card={padding:15,gap:10,borderRadius:18,backgroundColor:colors.card,borderWidth:1,borderColor:colors.border};
  const line={flexDirection:t('row-reverse','row'),alignItems:'center',flexWrap:'wrap',gap:8};
  function button(label, run, primary=false, submit=false, invalid=false) {
    const disabled=invalid||(submit&&!journal.ready);
    return <Pressable accessibilityRole="button" accessibilityState={{disabled}} disabled={disabled} onPress={run}
      style={({pressed})=>({borderRadius:13,minHeight:46,padding:12,justifyContent:'center',maxWidth:'100%',
        opacity:disabled ? 0.5 : pressed ? 0.78 : 1,backgroundColor:primary?colors.accent:colors.chip})}>
      <Text style={{textAlign:'center',fontWeight:'700',color:primary?colors.bg:colors.accent}}>{label}</Text>
    </Pressable>;
  }
  function field(label, current, set, limit=80, numeric=false) {
    return <TextInput style={{...ink,borderColor:colors.border,borderWidth:1,borderRadius:12,
      paddingHorizontal:12,minHeight:48,backgroundColor:colors.bg}}
      autoCorrect={false} value={current} keyboardType={numeric?'decimal-pad':'default'}
      placeholder={label} placeholderTextColor={colors.sub} accessibilityLabel={label}
      maxLength={limit} onChangeText={v=>{changes.current.fields++;setMessage('');set(v);}}/>;
  }
  const q=query.trim().toLowerCase();
  const matches=journal.customers.filter(c=>!!c.archived===archived&&
    [c.name,c.reference].some(s=>s.toLowerCase().includes(q)));
  const deals=matches.filter(c=>c.amountMinor!=null);
  const rows=dealsOnly?deals:matches;
  function resetListing(){
    reset();setLimit(12);setDealsOnly(false);setQuery('');
  }
  function reset(id=null){
    changes.current.card++;
    setEditing(id);setValue('');setOriginalName('');setAmount('');setMessage('');
    setReceipt({reference:'',amount:''});setReceiptLimit(4);
  }
  async function create(){
    if(!name.trim() || !validReference(reference.trim()))
      return setMessage(t('أدخل اسمًا ومرجعًا بحروف إنجليزية أو أرقام.','Enter a name and a reference starting with a letter or number.'));
    if(journal.customers.some(c=>c.reference===reference.trim().toUpperCase()))
      return setMessage(t('المرجع مسجّل بالفعل. ابحث عنه في العملاء أو الأرشيف.','Reference already in use. Check customers and archive.'));
    const {lead,card:opened,fields}=changes.current;
    if(await journal.save({op:'customer',name:name.trim(),reference:reference.trim(),
        ...(campaign.trim()?{campaign:campaign.trim()}:{}),})){
      if(changes.current.lead!==lead) return;
      setName('');setReference('');setCampaign('');
      if(changes.current.card!==opened || changes.current.fields!==fields) return;
      resetListing();setAdding(false);setArchived(false);
    }
  }
  async function update(c,op,fields={}){
    const {card:opened,fields:submitted}=changes.current;
    if(!await journal.save({op,customerId:c.id,...fields}) || changes.current.card!==opened) return;
    const changed=changes.current.fields!==submitted;
    if(op==='rename' && (changed || receiptRef || receiptAmount || amount)){
      setOriginalName(fields.name);
      return;
    }
    if(!changed) reset();
  }
  function receipts(c) {
    const balance=balanceFor(c);
    if(balance==null) return <Text accessibilityRole="alert" style={sub}>
      {t('تعذّر تأكيد الرصيد. حدّث السجل أولًا.','Balance unconfirmed. Refresh the record first.')}
    </Text>;
    const minor=amountInFils(receiptAmount);
    const ref=receiptRef.trim();
    const duplicate=!!ref&&journal.customers.some(row=>row.payments?.some(
      p=>p.reference?.toUpperCase()===ref.toUpperCase()));
    const savedHere=draft?.customerId===c.id && draft.customerRef===c.reference && matchesFields(draft);
    const conflict=!!draft && !savedHere;
    // Confirmation only covers the displayed draft and the exact input being replaced.
    const replacing=confirmRestore?.key===draftKey && confirmRestore?.entry===receipt
      && confirmRestore.version===journal.reviewVersion;
    function restore(){
      const latest=latestReview.current;
      if (!latest.ready || latest.version!==reviewVersion || latest.key!==draftKey) return;
      setConfirmRestore(null);
      changes.current.fields++;
      setReceipt(old=>old===receipt ? {reference:draft.reference,amount:(draft.amountMinor/100).toFixed(2)} : old);
    }
    const valid=!conflict&&!journal.storageWarning&&minor!=null&&minor<=balance&&validReceipt(ref)&&!duplicate;
    const phase=journal.receiptStep?.customerId===c.id && matchesFields(journal.receiptStep)
      ? journal.receiptStep.stage : null;
    const confirmed=duplicate && c.payments.some(p=>p.reference.toUpperCase()===ref.toUpperCase() && p.amountMinor===minor);
    const notice=!(ref||receiptAmount.trim()) ? '' :
      confirmed ? t('الإيصال مسجّل بالمبلغ ده. لا تسجّله مرة تانية.','Receipt confirmed for this amount. Do not submit again.') :
      phase==='storing' ? t('جارٍ حفظ المسودة. لا تغلق الشاشة قبل التأكيد.','Saving draft. Keep this screen open until confirmed.') :
      phase==='sending' && savedHere ? t('المسودة محفوظة على الجهاز. بانتظار تأكيد التحصيل.','Draft saved on this device. Waiting for payment confirmation.') :
      phase==='standalone' ? t('بانتظار التأكيد بدون مسودة محلية. لا تغلق الشاشة.','No local draft. Keep this screen open until confirmed.') :
      journal.storageWarning ? t('حفظ المسودة غير مؤكد. حدّث السجل وراجع الإيصالات.','Draft storage unconfirmed. Refresh and check receipts.') :
      savedHere ? t('تم حفظ المسودة فقط على الجهاز. تحقّق من التحصيل قبل أي محاولة جديدة.','Only the draft is saved locally. Confirm payment history before retrying.') :
      conflict ? t('المدخلات الجديدة غير محفوظة. راجع المسودة السابقة أولًا.','Not saved yet. Review the earlier draft first.') :
      journal.status==='offline' ? t('التحصيل غير مؤكد. راجع السجل قبل إعادة المحاولة.','Payment unconfirmed. Check receipts before retrying.') :
      t('المدخلات غير محفوظة. هتفقدها لو قفلت دلوقتي.','Not saved yet. Closing now will lose these entries.');
    const problem=receiptAmount.trim()&&minor==null?t('أدخل مبلغًا موجبًا حتى منزلتين عشريتين.','Enter a positive amount with up to two decimals.'):
      minor>balance?t('المبلغ أكبر من المتبقي.','Amount exceeds the balance.'):
      ref&&!validReceipt(ref)?t('٣ إلى ٦٤ رمزًا، ابدأ بحرف إنجليزي أو رقم. يُسمح أيضًا بالنقطة و / و - و _.','3–64 characters. Start with a letter or number. Use A–Z, 0–9, ., /, - or _.'):
      duplicate?t('مرجع الإيصال مستخدم بالفعل.','Receipt reference already in use.'):'';
    async function collect(){
      if(!valid||!journal.ready||archived||c.deliveredAt!=null) return;
      if(await journal.save({op:'collect',customerId:c.id,amountMinor:minor,reference:ref.toUpperCase()})){
        clearSubmitted();setReceiptLimit(4);
      }
    }
    return <View style={{gap:10}}>
      <View style={{...line,backgroundColor:colors.chip,padding:12,borderRadius:14}}>
        {[[t('المدفوع','Paid'),c.paidMinor],[t('المتبقي','Balance'),balance]].map(([label,sum])=>
          <View key={label} style={{flexGrow:1,flexBasis:104,gap:4}}>
            <Text style={sub}>{label}</Text>
            <Text style={{...ink,fontWeight:'700',fontVariant:['tabular-nums']}}>{money(sum)}</Text>
          </View>)}
      </View>
      <Text style={sub}>{t('محاكاة محلية فقط. لا يتم تحويل أي أموال.','Local simulation only. No money moves.')}</Text>
      {journal.draft?.customerId===c.id && journal.draft?.customerRef===c.reference &&
        <View style={{gap:8}}>
          <Text accessibilityLiveRegion="polite" style={sub}>{t('راجع الإيصالات قبل إعادة تسجيل المسودة. لم تُرسل تلقائيًا.','Review receipts first. This draft was not sent automatically.')}</Text>
          <Text style={ink}>{journal.draft.reference} · {money(journal.draft.amountMinor)}</Text>
          {balance>0 && c.deliveredAt==null && (replacing ? <>
            <Text accessibilityLiveRegion="polite" style={ink}>
              {t('الاسترجاع هيستبدل المبلغ والمرجع الحاليين.','Restoring will replace your current amount and reference.')}
            </Text>
            <View style={line}>
              {button(t('احتفظ بمدخلاتي','Keep my entries'),()=>setConfirmRestore(null))}
              {button(t('استبدل بالمسودة المحفوظة','Replace with saved draft'),restore,false,true)}
            </View>
          </> : button(t('استرجاع مسودة الإيصال','Restore receipt draft'),()=>{
            setConfirmDiscard(null);
            if(!savedHere && (receiptRef || receiptAmount)) setConfirmRestore({key:draftKey,entry:receipt,version:journal.reviewVersion});
            else restore();
          },false,true))}
        </View>}
      {c.deliveredAt==null&&(balance===0?
        button(t('تأكيد التسليم','Confirm delivery'),()=>journal.save({op:'deliver',customerId:c.id}),true,true):
        <>
          {/* Keep input limits above validated lengths so an invalid paste is not silently accepted. */}
          {field(t('مبلغ التحصيل بالدرهم','Receipt amount in AED'),receiptAmount,setReceiptAmount,64,true)}
          {field(t('مرجع الإيصال','Receipt reference'),receiptRef,setReceiptRef,96)}
          {!!notice&&<Text accessibilityLiveRegion="polite" style={{...ink,fontSize:14,lineHeight:21,
            padding:10,backgroundColor:colors.chip,borderRadius:10}}>{notice}</Text>}
          {!!problem&&<Text accessibilityLiveRegion="polite" style={sub}>{problem}</Text>}
          {button(t('تسجيل إيصال تجريبي','Record test receipt'),collect,true,true,!valid)}
        </>)}
      {c.payments.length>0&&<>
        <Text accessibilityRole="header" style={{...ink,fontWeight:'700'}}>{t('سجل الإيصالات','Receipt history')}</Text>
        {c.payments.slice().sort((a,b)=>b.at-a.at).slice(0,receiptLimit).map(p=>
          <View key={p.reference} style={{gap:4,paddingTop:8,borderTopWidth:1,borderColor:colors.border}}>
            <Text style={{...ink,fontWeight:'700'}}>{p.reference} · {money(p.amountMinor)}</Text>
            <Text style={sub}>{new Date(p.at).toLocaleString(t('ar-AE','en-AE'))}</Text>
          </View>)}
        {c.payments.length>receiptLimit&&button(t('إيصالات أخرى','More receipts'),()=>setReceiptLimit(n=>n+4))}
      </>}
    </View>;
  }
  return <View style={{gap:12}}>
    <View style={line}>
      {button(t('عميل جديد','New customer'),()=>{setAdding(!adding);reset();},true)}
      {button(archived?t('العملاء النشطون','Active customers'):t('الأرشيف','Archive'),()=>{
        setArchived(!archived);setAdding(false);resetListing();
      })}
    </View>
    {journal.storageWarning && <Text style={ink} accessibilityRole="alert">{t('تعذّر تأكيد تخزين المسودة. راجعها وحدّث الرصيد قبل التحصيل.','Draft storage unconfirmed. Review the draft and refresh before collecting.')}</Text>}
    {!!journal.draft && <View style={card}>
      <Text style={ink}>{t('مسودة إيصال غير مؤكدة للعميل','Unconfirmed draft for customer')} {journal.draft.customerRef} · {journal.draft.reference}</Text>
      <Text style={sub}>{t('افتح التفاصيل لمراجعتها. استبعاد المسودة لا يلغي إيصالًا مسجّلًا.','Open Details to review. Discarding the draft never voids a booked receipt.')}</Text>
      {button(t('استبعاد المسودة','Discard draft'),()=>{setConfirmRestore(null);setConfirmDiscard({key:draftKey,version:journal.reviewVersion});},false,true,!!journal.storageWarning)}
      {confirmDiscard?.key===draftKey &&
        (journal.storageWarning || confirmDiscard.version===journal.reviewVersion) && <View style={line}>
        {button(t('احتفظ بها','Keep it'),()=>setConfirmDiscard(null))}
        {button(t('تأكيد استبعاد المسودة','Confirm discard'),async()=>{
          if(await journal.discardDraft()){
            setConfirmDiscard(null);
            if(editing===draft.customerId && matchesFields(draft) && journal.customers.some(
              c=>c.id===editing && c.reference===draft.customerRef)) clearSubmitted();
          }
        },false,true,!!journal.storageWarning)}
      </View>}
    </View>}
    {adding && <View style={card}>
      <Text style={sub}>{t('استخدم بيانات وهمية فقط.','Use synthetic records only.')}</Text>
      {field(t('اسم العميل','Customer name'),name,editLead(setName))}
      {field(t('مرجع فريد مثل QA-101','Unique reference e.g. QA-101'),reference,editLead(setReference),32)}
      {field(t('الحملة الإعلانية (اختياري)','Ad campaign (optional)'),campaign,editLead(setCampaign))}
      {!!(name||reference||campaign) && <Text accessibilityLiveRegion="polite" style={sub}>
        {t('مدخلات العميل غير محفوظة. انتظر تأكيد الحفظ قبل الإغلاق.','Customer entries are unsaved. Wait for confirmation before closing.')}
      </Text>}
      {button(t('حفظ العميل','Save customer'),create,true,true)}
    </View>}
    {!!message && <Text accessibilityRole="alert" style={ink}>{message}</Text>}
    {field(t('بحث بالاسم أو المرجع','Search name or reference'),query,v=>{reset();setLimit(12);setQuery(v);})}
    {!!matches.length && <View style={{...line,gap:4,backgroundColor:colors.chip,padding:4,borderRadius:16}}>
      {[false,true].map(isDeal=>{
        const selected=dealsOnly===isDeal;
        const text=isDeal?t('بصفقة','With deal'):t('الكل','All');
        return <Pressable key={text} accessibilityRole="button" accessibilityState={{selected}}
          onPress={()=>{reset();setLimit(12);setDealsOnly(isDeal);}}
          style={{flex:1,minHeight:44,paddingVertical:7,borderRadius:12,justifyContent:'center',
            backgroundColor:selected?colors.card:'transparent'}}>
          <Text style={{...sub,fontWeight:'700',textAlign:'center',color:selected?colors.accent:colors.sub}}>
            {text}   {isDeal?deals.length:matches.length}
          </Text>
        </Pressable>;
      })}
    </View>}
    {journal.ready && !rows.length && <Text style={sub}>{t('مفيش عملاء مطابقين','No matching customers')}</Text>}
    {rows.slice(0,limit).map(c=>{
      const {open,done,note}=history(c);
      const edit=editing===c.id;
      const amountMinor=amountInFils(amount);
      return <View key={c.id} style={card}>
        <View style={line}>
          <View accessible={false} style={{width:40,height:40,justifyContent:'center',
            backgroundColor:colors.chip,borderRadius:14}}>
            <Text style={{fontSize:17,fontWeight:'800',textAlign:'center',color:colors.accent}}>
              {Array.from(c.name)[0]?.toUpperCase()}
            </Text>
          </View>
          <Text accessibilityRole="header" style={{...ink,flex:1,fontSize:18,fontWeight:'700'}}>{c.name}</Text>
        </View>
        <Text style={sub}>{c.reference} · {t('مفتوحة','Open')} {open} · {t('مكتملة','Done')} {done}</Text>
        {!!c.campaign&&<Text style={sub}>{t('الحملة','Campaign')} · {c.campaign}</Text>}
        {!!note && <Text style={ink}>{note}</Text>}
        {c.amountMinor!=null && <Text style={{...ink,color:colors.accent,fontWeight:'700'}}>
          {t('صفقة مسجّلة','Recorded deal')} · {money(c.amountMinor)}</Text>}
        {c.deliveredAt!=null&&<Text accessibilityLiveRegion="polite" style={{...ink,fontWeight:'700'}}>
          {t('تم التسليم','Delivered')} · {new Date(c.deliveredAt).toLocaleString(t('ar-AE','en-AE'))}</Text>}
        {archived?button(t('استرجاع العميل','Restore customer'),()=>update(c,'restore'),true,true):
         <View style={line}>
           {button(t('فتح متابعة','Open follow-up'),()=>onStart(c),true)}
           {button(t('التفاصيل','Details'),()=>{reset(edit?null:c.id);setValue(c.name);setOriginalName(c.name);})}
         </View>}
        {!archived&&edit&&<>
          {field(t('تعديل الاسم','Edit name'),value,setValue)}
          {originalName!==c.name ? <View style={{gap:8}}>
            <Text style={ink} accessibilityLiveRegion="polite">
              {t('اتغيّر الاسم أثناء التعديل. راجع المسودة والاسم الحالي.', 'The name changed while editing. Compare your draft with the saved name.')}
            </Text>
            {button(t('استخدام الاسم الحالي','Use saved name'),()=>{setValue(c.name);setOriginalName(c.name);})}
            {!!value.trim() && value.trim()!==c.name && button(t('مراجعة مسودتي','Review my draft'),()=>setOriginalName(c.name))}
          </View> : value.trim()!==c.name&&!!value.trim()&&button(t('حفظ الاسم','Save name'),
            ()=>update(c,'rename',{name:value.trim(),expectedName:originalName}),false,true)}
          {c.amountMinor==null && (done>0?<View style={{gap:8}}>
            {field(t('قيمة الصفقة بالدرهم','Deal amount in AED'),amount,setAmount,64,true)}
            {amountMinor!=null ? button(t('تسجيل الصفقة','Record deal'),()=>update(c,'deal',{amountMinor}),true,true)
              :<Text style={sub}>{t('أدخل قيمة موجبة حتى منزلتين عشريتين.','Enter a positive amount with up to two decimals.')}</Text>}
          </View>:<Text style={sub}>{t('أكمل متابعة أولًا لتسجيل الصفقة.','Complete a follow-up before recording a deal.')}</Text>)}
          {c.amountMinor!=null&&receipts(c)}
          {open===0 && button(t('أرشفة العميل','Archive customer'),()=>update(c,'archive'),false,true)}
        </>}
      </View>;
    })}
    {rows.length>limit && button(t('عرض المزيد','Show more')+' · '+(rows.length-limit),
      ()=>setLimit(n=>n+12))}
  </View>;
}
