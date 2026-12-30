import React, { useEffect, useRef, useState } from 'react';
import {
  AccessibilityInfo, Animated, BackHandler, Platform, Pressable, ScrollView, StyleSheet, Text,
  TextInput, useColorScheme, useWindowDimensions, View,
} from 'react-native';
import { catalogue, inventoryPage, formatPrice, planLines } from './inventory';
import { leadIds, addFollowUp, resolveInterest, hasOpen, ordered } from './followUps';

const colors = {
  light: { bg: '#dfe5ee', card: '#eff3f7', ink: '#192941', muted: '#455873',
    accent: '#2453af', tint: '#d7e3fa', line: '#cbd5e2', green: '#0a7067' },
  dark: { bg: '#151e2d', card: '#1e293b', ink: '#e6edf7', muted: '#b3c3d9',
    accent: '#a6c4ff', tint: '#2c4165', line: '#35455d', green: '#66dcc6' },
};
const art = [
  ['#9ccafa','#3b71b0','#113563','#ffeaad'], ['#f2bb91','#a46056','#623d55','#fff4bc'],
  ['#87d5dd','#267b8b','#17455d','#e9fdda'], ['#c6bbfa','#7063ab','#373966','#ffd39e'],
];

// Small, offline illustrations made from native Views, never remote listing photos.
function Skyline({ row, large }) {
  const [sky, mid, front, sun] = art[row.palette];
  const high = row.kind === 'offplan';
  return (
    <View accessible={false} style={{ backgroundColor: sky, overflow:'hidden',
      height: large ? 170 : 86, width: large ? '100%' : 74, borderRadius: 15 }}>
      <View style={{ position:'absolute', left:'12%', top:'10%', width:large ? 58 : 23,
        aspectRatio:1, borderRadius:40, backgroundColor:sun }} />
      {[37, 53, high ? 87 : 66, high ? 68 : 48, 32].map((height, i) => (
        <View key={i} style={{ position:'absolute', bottom:0, left:(i * 21 - 3) + '%',
          width:'23%', height: height + '%', backgroundColor:i % 2 ? mid : front,
          borderTopRightRadius:i === 2 ? 10 : 2, paddingVertical:5, justifyContent:'space-evenly' }}>
          {[0,1,2,3].map(w => <View key={w} style={{height: large ? 4 : 2,
            backgroundColor:w === row.palette ? sun : sky, opacity:0.75, marginHorizontal:'20%'}} />)}
        </View>
      ))}
    </View>
  );
}

function Transition({ children, reduced }) {
  const enter = useRef(new Animated.Value(reduced ? 1 : 0)).current;
  useEffect(() => {
    if (reduced) { enter.setValue(1); return; }
    const motion = Animated.timing(enter, { toValue:1, duration:220, useNativeDriver:true });
    motion.start();
    return () => motion.stop();
  }, [enter, reduced]);
  return <Animated.View style={{ gap:12, opacity:enter, transform:[{ translateY:
    enter.interpolate({ inputRange:[0,1], outputRange:[12,0] }) }] }}>{children}</Animated.View>;
}

function localTime(ms) {
  const date = new Date(ms);
  const two = n => String(n).padStart(2,'0');
  return [date.getFullYear(), two(date.getMonth()+1), two(date.getDate())].join('-') +
    '  ' + two(date.getHours()) + ':' + two(date.getMinutes());
}

export function InventoryScreen({ initialLanguage='ar', onLanguageChange, lang, theme, onThemeChange, journal, JournalStatus, CustomerPanel } = {}) {
  const [language, setLanguage] = useState(initialLanguage);
  const [mode, setMode] = useState(null);
  const [text, setText] = useState('');
  const [kind, setKind] = useState('all');
  const [page, setPage] = useState(0);
  const [selected, select] = useState(null);
  const [followUps, showFollowUps] = useState(false);
  const tasks = journal.data ?? [];
  const [clients, showClients] = useState(false);
  const [chosen, setChosen] = useState(null);
  const [note, setNote] = useState('');
  const choices = [...journal.customers.filter(c=>!c.archived).map(c=>c.leadId), ...leadIds];
  const [limit, setLimit] = useState(5);
  const [leadId, setLead] = useState(null);
  const [unitId, setUnit] = useState(null);
  const [delay, setDelay] = useState('hour');
  const [reduced, setReduced] = useState(true);
  const deviceMode = useColorScheme();
  const dark = (theme || mode || deviceMode) === 'dark';
  const c = dark ? colors.dark : colors.light;
  const rtl = (lang || language) === 'ar';
  const locale = rtl ? 'ar' : 'en';
  const t = (ar, en) => rtl ? ar : en;
  const row = { flexDirection: rtl ? 'row-reverse' : 'row', alignItems:'center', gap:10 };
  const type = { color:c.ink, textAlign:t('right','left'), writingDirection:t('rtl','ltr') };
  const muted = [type,{ color:c.muted, fontSize:14 }];
  const title = [type,{ fontSize:22, fontWeight:'800' }];
  const card = [s.card, { backgroundColor:c.card, borderColor:c.line }];
  const { width, fontScale } = useWindowDimensions();
  const compact = width / fontScale < 330;
  const result = inventoryPage({ text, kind, page });
  const scroll = useRef(null);
  const prior = useRef(0);

  useEffect(() => {
    let active = true;
    const changed = value => { if (active) setReduced(value); };
    AccessibilityInfo.isReduceMotionEnabled().then(changed).catch(() => changed(true));
    const sub = AccessibilityInfo.addEventListener('reduceMotionChanged', changed);
    return () => { active = false; sub.remove(); };
  }, []);
  useEffect(() => {
    if (Platform.OS !== 'android' || (!selected && !followUps && !clients)) return;
    const handler = BackHandler.addEventListener('hardwareBackPress', () => {
      if (selected) select(null);
      else if (clients) showClients(false);
      else showFollowUps(false);
      return true;
    });
    return () => handler.remove();
  }, [selected, followUps, clients]);
  useEffect(() => {
    const frame = requestAnimationFrame(() => scroll.current?.scrollTo({
      y: selected || followUps || clients ? 0 : prior.current, animated:false,
    }));
    return () => cancelAnimationFrame(frame);
  }, [selected, followUps, clients, kind, page]);

  function button(label, onPress, active=false, disabled=false) {
    return <Pressable accessibilityRole="button" accessibilityState={{selected:active,disabled}}
      disabled={disabled} onPress={onPress} style={({pressed}) => [s.button,
        {backgroundColor:active ? '#315ec9' : c.card, opacity:disabled ? 0.45 : pressed ? 0.65 : 1}]}>
      <Text style={{ color:active ? '#ffffff' : c.accent, fontWeight:'700', textAlign:'center' }}>{label}</Text>
    </Pressable>;
  }
  function category(item) {
    if (item.kind === 'offplan') return t('قيد الإنشاء','Off-plan');
    if (item.offer === 'rent') return t('للإيجار','For rent');
    return item.offer === 'sale' ? t('للبيع','For sale') : (item.offer ?? '—');
  }
  function area(value) {
    return value == null || value === '' ? '—' : value + t(' قدم²',' sq ft');
  }
  function statusLabel(status) {
    const values = { available:t('متاح','Available'), reserved:t('محجوز','Reserved'),
      sold:t('مباع','Sold'), rented:t('مؤجر','Rented'), off_market:t('خارج السوق','Off market'),
      active:t('نشط','Active'), upcoming:t('قريبًا','Upcoming'), sold_out:t('مباع بالكامل','Sold out'),
      handed_over:t('تم التسليم','Handed over') };
    return Object.prototype.hasOwnProperty.call(values,status) ? values[status] : status;
  }
  function changePage(value) {
    prior.current = 0;
    setPage(value);
  }
  function reset() {
    changePage(0); setText(''); setKind('all');
  }
  function openProperty(property, task) {
    setLead(task?.leadId ?? chosen);
    setNote('');
    setChosen(null);
    setUnit(task?.unitId ?? null);
    setDelay('hour');
    select(property);
  }
  function changeTab(showTasks) {
    select(null);
    showClients(false);
    setChosen(null);
    showFollowUps(showTasks);
  }
  function leadName(id) {
    if (id > 3) return journal.customers.find(c=>c.leadId===id)?.name ?? t('عميل سابق','Earlier customer');
    return t('ليد ' + '٠١٢٣٤٥٦٧٨٩'[id], 'Lead ' + id);
  }
  const choice = { propertyKey:selected?.key, unitId, leadId, delay };
  const duplicate = hasOpen(tasks, choice);
  const pending = tasks.filter(task => task.completedAt == null).length;
  async function saveFollowUp() {
    if (!leadId || duplicate || !resolveInterest(catalogue, choice)) return;
    const now = Date.now();
    const proposed = addFollowUp(tasks, catalogue, choice, now, choices);
    if (proposed === tasks) return;
    const { propertyKey, dueAt } = proposed[proposed.length - 1];
    if (!await journal.save({op:'schedule', propertyKey, dueAt, leadId, unitId,
      ...(note.trim()?{note:note.trim()}:{})})) return;
    setLimit(current => Math.max(current, pending + 1));
    changeTab(true);
  }
  const details = selected && [
    [t('المعرّف المحلي','Local ID'), selected.id],
    ...(selected.reference != null ? [[t('المرجع','Reference'), selected.reference]] : []),
    ...(selected.source != null ? [[t('المصدر','Source'), selected.source]] : []),
    ...(selected.sourceId != null ? [[t('معرّف المصدر','Source ID'), selected.sourceId]] : []),
    ...(selected.externalId != null ? [[t('مرجع خارجي','External ID'), selected.externalId]] : []),
    [t('المدينة','City'), selected.city[locale]], [t('نوع العرض','Offer'), category(selected)],
    [t('الحالة','Status'), statusLabel(selected.status)],
    [t('تاريخ تسجيل السعر','Price recorded'), selected.priceAt],
    ...(selected.kind === 'offplan'
      ? [[t('المطور','Developer'), selected.developer[locale]],
        [t('إجمالي الوحدات','Total units'), selected.units],
        [t('المباع','Sold'), selected.sold], [t('المتاح حسب المصدر','Available per source'), selected.available],
        [t('موعد التسليم','Handover date'), selected.handover]]
      : [[t('غرف النوم','Bedrooms'), selected.rooms], [t('الحمامات','Bathrooms'), selected.baths],
        [t('الطابق','Floor'), selected.floor], [t('المساحة','Area'), area(selected.areaSqft)]]),
  ];
  const plan = planLines(selected?.plan, locale);
  return (
    <ScrollView ref={scroll} style={{ flex:1, backgroundColor:c.bg, direction:'ltr' }}
      keyboardShouldPersistTaps="handled" keyboardDismissMode="on-drag" contentContainerStyle={s.body}
      onScroll={e => { if (!selected && !followUps && !clients) prior.current = Math.max(0, e.nativeEvent.contentOffset.y); }}
      scrollEventThrottle={32}>
      <View style={[row, s.wrap]}>
        <Text style={{ color:c.accent, fontWeight:'800', fontSize:16, flex:1, minWidth:84,
          textAlign:type.textAlign }}>BARQ360{width / fontScale < 390?'\n':' '}Real Estate</Text>
        {!lang && button(t('English','العربية'), () => { const next=t('en','ar'); setLanguage(next); onLanguageChange?.(next); })}
        {(!theme || onThemeChange) && button(dark ? t('فاتح','Light') : t('داكن','Dark'),
          () => (onThemeChange || setMode)(dark ? 'light' : 'dark'))}
      </View>
      <Text style={muted}>{t('معاينة محلية · بيانات وهمية','Local preview · Synthetic data')}</Text>
      {!selected && <JournalStatus journal={journal} ar={rtl} ink={c.muted} accent={c.accent}/>}
      {!selected && <View style={[row,s.wrap]}>
        {button(t('العقارات','Inventory'), () => changeTab(false), !followUps && !clients)}
        {button(t('المتابعات','Follow-ups') + '  ·  ' + (journal.data ? pending : '—'), () => changeTab(true), followUps)}
        {button(t('العملاء','Customers'), () => {changeTab(false); showClients(true);}, clients)}
      </View>}
      {clients ? <CustomerPanel ar={rtl} journal={journal}
        colors={{text:c.ink,sub:c.muted,accent:c.accent,card:c.card,bg:c.bg,chip:c.tint,border:c.line}}
        history={customer=>{
          const owned=tasks.filter(x=>x.leadId===customer.leadId);
          const done=owned.filter(x=>x.completedAt!=null).length;
          return {open:owned.length-done,done,note:owned[owned.length-1]?.note};
        }}
        onStart={customer=>{changeTab(false);reset();setChosen(customer.leadId);}}/> : selected ? (
        <Transition key={selected.key} reduced={reduced}>
          <View style={row}>{button(followUps ? t('العودة للمتابعات','Back to follow-ups') :
            t('العودة للعقارات','Back to inventory'), () => select(null))}</View>
          <View style={card}>
            <Skyline row={selected} large />
            <Text accessibilityRole="header" style={title}>{selected.name[locale]}</Text>
            <Text style={[type,s.price,{color:c.green}]}>{formatPrice(selected,locale)}</Text>
            {selected.partial && <Text style={[muted,{fontWeight:'700'}]}>
              {t('البيانات الواردة من المصدر غير مكتملة','Incomplete source data')}
            </Text>}
          </View>
          <View style={card}>
            <Text accessibilityRole="header" style={[type,s.sub]}>{t('تسجيل اهتمام ومتابعة','Record interest and follow up')}</Text>
            {selected.kind === 'offplan' && <View style={[row,s.options]}>
              {button(t('المشروع بالكامل','Entire project'), () => setUnit(null), unitId == null)}
              {selected.unitRows?.filter(u => u.id != null && String(u.id).trim()).map(unit => (
                <View key={unit.id}>{button(t('وحدة ','Unit ') + unit.id, () => setUnit(unit.id), unitId === unit.id)}</View>
              ))}
            </View>}
            <Text style={muted}>{t('اختر الليد','Choose a lead')}</Text>
            <View style={[row,s.options]}>
              {choices.map(id => <View style={{maxWidth:'100%'}} key={id}>{button(leadName(id),
                () => {if (leadId!==id) setNote(''); setLead(id);}, leadId === id)}</View>)}
            </View>
            <JournalStatus journal={journal} ar={rtl} ink={c.muted} accent={c.accent}/>
            {duplicate ? <>
              <Text accessibilityLiveRegion="polite" style={muted}>{t('له متابعة مفتوحة لهذا الاختيار','Already scheduled for this selection')}</Text>
              {button(t('عرض المتابعات','View follow-ups'), () => changeTab(true), true)}
            </> : <>
              <Text style={muted}>{t('موعد المتابعة','Follow-up time')}</Text>
              <View style={[row,s.options]}>
                {button(t('بعد ساعة','In an hour'), () => setDelay('hour'), delay === 'hour')}
                {button(t('غدًا','Tomorrow'), () => setDelay('tomorrow'), delay === 'tomorrow')}
                {button(t('بعد ٣ أيام','In 3 days'), () => setDelay('days'), delay === 'days')}
              </View>
              <TextInput value={note} onChangeText={setNote} maxLength={160} style={[type,card,{minHeight:48}]}
                accessibilityLabel={t('ملاحظة اختيارية','Optional note')} placeholder={t('ملاحظة اختيارية','Optional note')}
                placeholderTextColor={c.muted}/>
              {button(t('حفظ المتابعة','Save follow-up'), saveFollowUp, true, !journal.ready || leadId == null)}
            </>}
          </View>
          <View style={card}>
            <Text accessibilityRole="header" style={[type,s.sub]}>{t('تفاصيل العقار','Property details')}</Text>
            {details.map(([label,value]) => (
              <View key={label} style={[row,s.wrap,{ borderTopColor:c.line,borderTopWidth:1,paddingTop:14 }]}>
                <Text style={muted}>{label}</Text>
                <Text selectable style={[type,{fontWeight:'700',maxWidth:'100%'}]}>{value ?? '—'}</Text>
              </View>
            ))}
          </View>
          {selected.kind === 'offplan' && <>
            <View style={card}>
              <Text accessibilityRole="header" style={[type,s.sub]}>{t('خطة السداد','Payment plan')}</Text>
              {plan.length ? plan.map((line,index) => (
                <Text key={index} style={type}>{line}</Text>
              )) : <Text style={muted}>{t('لم ترد خطة سداد','No plan reported')}</Text>}
            </View>
            <View style={card}>
              <Text accessibilityRole="header" style={[type,s.sub]}>{t('الوحدات المسجّلة','Reported units')}</Text>
              {selected.unitRows == null && <Text style={muted}>{t('لم ترد تفاصيل الوحدات','Unit details not reported')}</Text>}
              {selected.unitRows?.length === 0 && <Text style={muted}>{t('القائمة الواردة فارغة','The reported list is empty')}</Text>}
              {selected.unitRows?.map((unit,index) => (
                <View key={unit.id == null ? 'position-' + index : 'unit-' + unit.id}
                  style={[s.unit,{backgroundColor:c.tint}]}>
                  <View style={[row,s.wrap]}>
                    <Text style={[type,s.price]}>{unit.id ?? '—'}</Text>
                    <Text style={[type,s.price,{color:c.accent}]}>{formatPrice({
                      price: unit.price, currency: unit.currency ?? selected.currency,
                    },locale)}</Text>
                  </View>
                  <Text style={muted}>{t('غرف النوم','Bedrooms')}  {unit.bedrooms ?? '—'}  ·  {area(unit.size)}</Text>
                </View>
              ))}
            </View>
          </>}
        </Transition>
      ) : followUps ? (
        <Transition key="tasks" reduced={reduced}>
          <Text accessibilityRole="header" style={title}>{t('متابعات الليدز','Lead follow-ups')}</Text>
          <Text accessibilityLiveRegion="polite" style={muted}>
            {t('مفتوحة','Open')} {journal.data ? pending : '—'}  ·  {t('منتهية','Done')} {journal.data ? tasks.length - pending : '—'}
          </Text>
          {journal.ready && !tasks.length && <View style={card}>
            <Text style={type}>{t('افتح وحدة أو مشروع واختار الليد وموعد المتابعة.',
              'Open a listing or project, choose a lead and schedule a follow-up.')}</Text>
            {button(t('تصفح العقارات','Browse inventory'), () => changeTab(false), true)}
          </View>}
          {ordered(tasks).slice(0,limit).map(task => {
            const interest = resolveInterest(catalogue, task);
            const property = interest?.property;
            const unit = interest?.unit;
            return <View key={task.id} style={card}>
              <View style={[row,s.wrap]}>
                <Text style={[type,s.sub]}>{leadName(task.leadId)}</Text>
                <Text style={[type,s.price,{color:c.green}]}>
                  {task.completedAt == null ? t('مفتوحة','Open') : t('مكتملة','Completed')}
                </Text>
              </View>
              {!!task.note && <Text style={type}>{task.note}</Text>}
              {property ? <>
                <Text style={[type,s.sub]}>{property.name[locale]}{unit ? t('  ·  وحدة ','  ·  Unit ') + unit.id : ''}</Text>
                <Text style={muted}>{property.id}  ·  {category(property)}  ·  {formatPrice(unit ?
                  { price:unit.price, currency:unit.currency ?? property.currency } : property, locale)}</Text>
              </> : <Text style={muted}>{t('تعذر تحديد العقار','Property unavailable')}</Text>}
              <Text style={type}>{t('الموعد','Due')}  ·  {localTime(task.dueAt)}</Text>
              {task.completedAt != null && <Text style={muted}>{t('تمت في','Finished')}  ·  {localTime(task.completedAt)}</Text>}
              <View style={[row,s.wrap]}>
                {property && button(t('عرض العقار','View property'), () => openProperty(property, task))}
                {task.completedAt == null && button(t('إتمام المتابعة','Mark complete'),
                  () => journal.save({op:'complete', id:task.id}), true, !journal.ready)}
              </View>
            </View>;
          })}
          {tasks.length > limit && button(t('عرض المزيد','Show more'), () => setLimit(n => n + 5))}
        </Transition>
      ) : (
        <>
          <View style={[row,s.wrap]}>
            <Text accessibilityRole="header" style={title}>{t('المخزون العقاري','Property inventory')}</Text>
            <Text accessibilityLiveRegion="polite" style={muted}>{result.total} / {catalogue.length}</Text>
          </View>
          {chosen!=null && <Text style={[type,{color:c.green,fontWeight:'700'}]}>
            {t('اختر عقارًا لمتابعة ','Choose a property for ')}{leadName(chosen)}
          </Text>}
          <TextInput value={text} onChangeText={v => { setText(v); changePage(0); }}
            autoCorrect={false} autoCapitalize="none" accessibilityLabel={t('بحث','Search')}
            placeholder={t('الاسم أو المدينة أو المرجع','Name, city or reference')}
            placeholderTextColor={c.muted} style={[type,card,{fontSize:16,minHeight:52}]} />
          <View style={[row,{flexWrap:'wrap'}]}>
            {button(t('الكل','All'), () => {setKind('all'); changePage(0);}, kind === 'all')}
            {button(t('العروض','Listings'), () => {setKind('listing'); changePage(0);}, kind === 'listing')}
            {button(t('قيد الإنشاء','Off-plan'), () => {setKind('offplan'); changePage(0);}, kind === 'offplan')}
          </View>
          <Transition key={kind + page} reduced={reduced}>
            {!result.total && <View style={card}><Text style={type}>{t('مفيش نتائج مطابقة','No matches found')}</Text>
              {button(t('مسح البحث والفلاتر','Clear search and filters'),reset,true)}</View>}
            {result.items.map(item => (
              <Pressable key={item.key} accessibilityRole="button" onPress={() => openProperty(item)}
                style={({pressed}) => [card, row, pressed && {backgroundColor:c.tint}]}>
                {!compact && <Skyline row={item} />}
                <View style={{flex:1,gap:5}}>
                  <Text style={[type,{fontSize:17,fontWeight:'700'}]}>{item.name[locale]}</Text>
                  <Text style={muted}>{item.city[locale]}  ·  {category(item)}</Text>
                  <Text style={[type,s.price,{color:c.green}]}>{formatPrice(item,locale)}</Text>
                </View>
                <Text style={{ color:c.accent,fontSize:25 }}>{t('‹','›')}</Text>
              </Pressable>
            ))}
            {result.pages > 1 && <View style={[row,s.wrap]}>
              {button(t('السابق','Previous'), () => changePage(page - 1), false, result.page === 0)}
              <Text style={muted}>{result.page + 1} / {result.pages}</Text>
              {button(t('التالي','Next'), () => changePage(page + 1), false, result.page + 1 === result.pages)}
            </View>}
          </Transition>
        </>
      )}
    </ScrollView>
  );
}
const s = StyleSheet.create({
  body:{ width:'100%', maxWidth:720, alignSelf:'center', paddingHorizontal:16, paddingTop:16,
    paddingBottom:55, gap:14 },
  wrap:{ flexWrap:'wrap', justifyContent:'space-between' },
  options:{ flexWrap:'wrap', gap:6 },
  button:{ minHeight:46, minWidth:49, justifyContent:'center', paddingHorizontal:13,
    paddingVertical:8, borderRadius:14 },
  card:{ padding:14, gap:14, borderRadius:20, borderWidth:1 },
  sub:{ fontSize:18, fontWeight:'800' },
  unit:{ padding:14, gap:8, borderRadius:14 },
  price:{ fontWeight:'800', fontSize:16 },
});

export default InventoryScreen;
