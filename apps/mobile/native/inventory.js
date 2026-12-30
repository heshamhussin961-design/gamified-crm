// Read-only native preview. These imaginary buildings have no connection to a CRM.
const cities = [
  { ar: 'دبي', en: 'Dubai' }, { ar: 'أبوظبي', en: 'Abu Dhabi' }, { ar: 'الشارقة', en: 'Sharjah' },
];
const names = [
  ['شرفة القمر', 'Moon Terrace'], ['حدائق المدار', 'Orbit Gardens'],
  ['دار الأفق', 'Horizon House'], ['نوافذ المرفأ', 'Harbour Windows'],
  ['فناء السحاب', 'Cloud Court'], ['برج النسيم', 'Breeze Tower'],
  ['شرفات الواحة', 'Oasis Terraces'], ['تلال اللؤلؤ', 'Pearl Ridge'],
  ['جناح النخيل', 'Palm Pavilion'], ['أروقة الفجر', 'Dawn Arcade'],
  ['ساحة الصفصاف', 'Willow Square'], ['رواق الزمرد', 'Emerald Gallery'],
  ['مساكن النورس', 'Gull Residences'], ['منارة الموج', 'Wave Beacon'],
];
function present(value) {
  return value !== null && value !== undefined && String(value).trim() !== '';
}

function localized(value, ar) {
  const fallback = present(value) ? String(value) : present(ar) ? String(ar) : '—';
  return { ar: present(ar) ? String(ar) : fallback, en: fallback };
}

function identity(org, table, id) {
  if (!present(id)) throw Error('Missing inventory ID');
  return JSON.stringify([String(org ?? ''), table, String(id)]);
}

function unique(ids, key) {
  if (ids.has(key)) throw Error('Duplicate inventory identity');
  ids.add(key);
}

function hasPlan(value) {
  return typeof value === 'object' && value !== null ? Object.keys(value).length > 0 : present(value);
}

// Preserve database identifiers verbatim. Table and organisation are part of
// the render identity. Source references are never used to join local records.
function legacyInventory({ listings = [], offplan_projects = [], offplan_source_data = [] }) {
  const ids = new Set(), sources = new Set(), details = new Map();
  for (const data of offplan_source_data) {
    const key = identity(data.organization_id, 'offplan', data.project_id);
    if (details.has(key)) throw Error('Duplicate project source');
    details.set(key, data);
  }
  function normalize(record, project) {
    const kind = project ? 'offplan' : 'listing';
    const key = identity(record.organization_id, kind, record.id);
    unique(ids, key);
    if (present(record.source_id) && present(record.source)) {
      unique(sources, identity(record.organization_id, [kind, record.source], record.source_id));
    }
    const common = {
      key, kind, id:record.id, palette:(ids.size - 1) % 4,
      reference:record.reference_number ?? null, sourceId:record.source_id ?? null,
      source:record.source ?? null, externalId:record.external_id ?? null,
      city:localized(record.city, record.city_ar), status:record.status ?? null,
      location:localized(record.location, record.location_ar),
      currency:record.currency ?? null, priceAt:record.price_recorded_at ?? null,
    };
    if (!project) return {
      ...common, name:localized(record.title, record.title_ar), offer:record.listing_type ?? null,
      price:record.price ?? null, rooms:record.bedrooms ?? null, baths:record.bathrooms ?? null,
      areaSqft:record.area_sqft ?? null, floor:record.floor_number ?? null,
    };
    const child = details.get(key);
    details.delete(key);
    if (record.original && child?.original) throw Error('Duplicate project source');
    const original = record.original ?? child?.original;
    if (present(original?.id) && present(record.source_id) && String(record.source_id) !== String(original.id)) {
      throw Error('Project source mismatch');
    }
    const parts = original?.sections;
    const part = name => parts?.[name]?.status === 200 ? parts[name].data : null;
    const data = part('units');
    const unitRows = Array.isArray(data) ? data : Array.isArray(data?.results) ? data.results : null;
    const unitIds = new Set();
    for (const unit of unitRows ?? []) {
      if (!unit || typeof unit !== 'object') throw Error('Invalid unit');
      if (present(unit.id)) unique(unitIds, String(unit.id));
    }
    const plan = hasPlan(record.payment_plan) ? record.payment_plan : part('payment_plan');
    return {
      ...common, name:localized(record.name, record.name_ar), developer:localized(record.developer,record.developer_ar),
      price:record.price_from ?? null, upper:record.price_to ?? null, handover:record.handover_date ?? null,
      units:record.total_units ?? null, sold:record.sold_units ?? null,
      // Unsold units may be reserved. Never infer availability by subtraction.
      available:record.available_units ?? part('buildings/statistics')?.all_buildings_stats?.available_units ?? null,
      unitRows, plan:hasPlan(plan) ? plan : null,
      partial:record.source_complete === false || original?.complete === false || Boolean(original?.errors?.length)
        || Boolean(data?.next) || (present(data?.count) && data.count !== unitRows?.length)
        || Boolean(parts?.units && parts.units.status !== 200),
    };
  }
  const rows = [...listings.map(row => normalize(row,false)), ...offplan_projects.map(row => normalize(row,true))];
  if (details.size) throw Error('Missing source parent');
  return rows;
}

function money(value) {
  const [whole, fraction] = String(value).split('.');
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (fraction == null ? '' : '.' + fraction);
}

function formatPrice(row, lang) {
  const low = present(row.price), high = present(row.upper);
  if (!low && !high) return '—';
  const prefix = !low ? (lang === 'ar' ? 'حتى ' : 'Up to ')
    : row.kind === 'offplan' && !high ? (lang === 'ar' ? 'من ' : 'From ') : '';
  const amount = [row.price, row.upper].filter(present).map(money).join(' – ');
  const currency = row.currency === 'AED' && lang === 'ar' ? 'درهم' : row.currency;
  return prefix + amount + (present(currency) ? ' ' + currency : '');
}

const planLabels = {
  payment_plan_name:['اسم الخطة','Plan'], name:['الاسم','Name'], steps:['القسط','Step'],
  percentage:['النسبة','Percentage'], amount:['المبلغ','Amount'], date:['التاريخ','Date'],
  has_post_handover:['سداد بعد التسليم','Post-handover'], currency:['العملة','Currency'],
  results:['خطة','Plan'], label:['البيان','Label'], count:['العدد','Count'],
};

function planLines(value, lang, label = '', prefix = '') {
  const ar = lang === 'ar';
  if (Array.isArray(value)) {
    return value.flatMap((item, i) => planLines(item, lang, label, prefix + (i + 1) + ' · '));
  }
  if (value && typeof value === 'object') {
    return Object.entries(value).flatMap(([k,v]) =>
      planLines(v, lang, k, prefix + (planLabels[k]?.[ar ? 0 : 1] ?? k.replace(/_/g, ' ')) + ' '));
  }
  if (!present(value)) return [];
  const text = typeof value === 'boolean' ? (value ? (ar ? 'نعم' : 'Yes') : (ar ? 'لا' : 'No')) : String(value);
  return [prefix + text + (label === 'percentage' && !text.includes('%') ? '%' : '')];
}

const catalogue = names.map(([ar, en], i) => {
  const city = cities[i % 3];
  const shared = {
    id:'BRQ-' + String(i + 1).padStart(3,'0'), city:city.en, city_ar:city.ar, currency:'AED',
    price_recorded_at:i % 3 ? '2026-10-12T09:00:00+04:00' : null,
  };
  const rent = i % 4 === 2;
  const price = rent ? 74000 + i * 3500 : 725000 + i * 91000;
  const [row] = i % 2 ? legacyInventory({offplan_projects:[{
    ...shared, name:en, name_ar:ar, source:'Sample', source_id:500 + i,
    developer:'Sample Works', developer_ar:'المطور التجريبي', status:'active',
    total_units:120 + i * 8, available_units:54 - i * 2, sold_units:i === 1 ? 0 : null,
    handover_date:(2028 + (i % 3)) + '-06-30', price_from:price,
    payment_plan:{steps:[{percentage:20, date:'2027-03-01'}, {percentage:80, date:(2028 + (i % 3)) + '-06-30'}]},
    original:{id:500 + i, sections:{units:{status:200, data:{results:[
      {id:'S-' + i, bedrooms:0, size:510, price}, {id:'A-' + i, bedrooms:1, size:850, price:null},
    ]}}}},
  }]}) : legacyInventory({listings:[{
    ...shared, title:en, title_ar:ar, reference_number:'U-' + i, status:'available',
    listing_type:rent ? 'rent' : 'sale', price:i === 2 ? null : price, bedrooms:(i / 2) % 4,
    bathrooms:1, floor_number:i, area_sqft:820 + 80 * i,
  }]});
  return {...row, palette:i % 4};
});

function clean(value) {
  return String(value ?? '').trim().toLowerCase().replace(/[\u064b-\u065f\u0640]/g, '')
    .replace(/[أإآ]/g, 'ا').replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
}

function inventoryPage({ kind = 'all', text = '', page = 0, rows = catalogue }) {
  const query = clean(text);
  const found = rows.filter(row =>
    (kind === 'all' || row.kind === kind) &&
    [row.id, row.reference, row.sourceId, row.externalId, row.name.ar, row.name.en, row.city.ar, row.city.en].some(v => clean(v).includes(query)));
  const size = 5;
  const pages = Math.max(1, Math.ceil(found.length / size));
  const current = Math.min(Math.max(0, page), pages - 1);
  return { items: found.slice(current * size, current * size + size),
    total: found.length, pages, page: current };
}

module.exports = { catalogue, inventoryPage, legacyInventory, formatPrice, planLines };
