import { type KeyboardEvent as ReactKeyboardEvent } from 'react';
import { readAllListings, readListingPage, readProject, useAllListings, useCatalogRead } from './listingData';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import {
  Alert, App, Button, Card, Col, DatePicker, Descriptions, Drawer, Empty, Form, Image, Input, InputNumber, List, Modal, Pagination, Popconfirm, Row, Segmented, Spin,
  Select, Space, Table, Tag, Typography, Upload,
} from 'antd';
import { AppstoreOutlined, DeleteOutlined, DownloadOutlined, EditOutlined, LinkOutlined, PlusOutlined, SaveOutlined, SendOutlined, TableOutlined, UploadOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import OffplanCatalog from '../components/OffplanCatalog';
import { projectMapCard } from '../components/ProjectMapCard';
import { bindProjectMapPreview } from '../components/ProjectMapPreview';
import { createProjectMap } from '../components/ProjectMapNavigation';
import type { TileStatus } from '../components/ProjectTiles';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { api, apiUpload } from '../api';
import { isEn, t } from '../i18n';
import { ago, d, Err, Kpis, money, PageTitle, POLL, useAction, useApi } from '../hooks';
import { LISTING_STATUS, OFFPLAN_STATUS, opts, PROPERTY_TYPE } from '../labels';
import { isManager, useMe } from '../me';
import { Documents, downloadDocument } from '../components/Records';

const priceSources:Record<string,string> = {
  inventory:t('مخزون الشركة'), project:t('كتالوج المشاريع'), propertyfinder:'Property Finder', reelly:'Reelly',
};
function priceEvidence(row:any) {
  const dateLabel = row.price_date_kind==='source' ? t('تاريخ السعر')
    : row.price_date_kind==='recorded' ? t('تاريخ تسجيل السعر') : t('تاريخ مراجعة السعر');
  return [priceSources[row.price_source], row.price_as_of && dateLabel+' '+d(row.price_as_of)].filter(Boolean).join(' · ');
}
function quotePrice(row:any) {
  const value = row.price ?? row.price_from;
  if (value==null) return '—';
  return row.currency && row.currency!=='AED' ? Number(value).toLocaleString('en-US')+' '+row.currency : money(value);
}

async function uploadFile(file: File, category: string, entityType = 'general', entityId?: string) {
  const fd = new FormData();
  fd.append('file', file); fd.append('title', file.name); fd.append('category', category); fd.append('entity_type', entityType);
  if (entityId) fd.append('entity_id', entityId);
  const d = await apiUpload<any>('/api/documents', fd);
  const doc = d?.document || d;
  return doc.file_url || doc.url || doc.public_url;
}

/* ═══════════════ العقارات ═══════════════ */
function openCard(label: string, open: () => void) {
  return {
    role: 'button', tabIndex: 0, 'aria-label': label, 'aria-haspopup': 'dialog' as const, onClick: open,
    onKeyDown: (event: ReactKeyboardEvent<HTMLDivElement>) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        if (!event.repeat) open();
      }
    },
  };
}

function listingKind(kind?: string | null) {
  return kind === 'sale' ? t('بيع') : kind === 'rent' ? t('إيجار') : '—';
}

function hasNumber(value: unknown): value is string | number {
  return (typeof value === 'number' || (typeof value === 'string' && value.trim() !== ''))
    && Number.isFinite(Number(value));
}

function unitArea(squareFeet: unknown, legacyArea: unknown) {
  if (hasNumber(squareFeet)) return `${squareFeet} sqft`;
  // A bare legacy area does not specify square feet or metres.
  return hasNumber(legacyArea) ? t('{0} (وحدة القياس غير محددة)', legacyArea) : '—';
}

function projectPrice(from: unknown, to: unknown) {
  if (!hasNumber(from)) return hasNumber(to) ? t('حتى {0}', money(to)) : '—';
  return hasNumber(to) ? `${money(from)} – ${money(to)}` : t('من {0}', money(from));
}

function unitCounts(total: unknown, sold: unknown) {
  return t('{0} وحدة — {1} مباعة', hasNumber(total) ? total : '—', hasNumber(sold) ? sold : '—');
}

export function ListingsPage() {
  const { me } = useMe();
  const [f, applyFilters] = useState<{ q?: string; listing_type?: string; property_type?: string; status?: string; bedrooms?: number }>({});
  const [view, setView] = useState<'grid' | 'table'>('grid');
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState('');
  const setF = (filters: typeof f) => { applyFilters(filters); setPage(1); };
  const qs = new URLSearchParams({ per_page: '24', page: String(page) });
  Object.entries(f).forEach(([k, v]) => v !== undefined && v !== '' && qs.set(k === 'q' ? 'search' : k, k === 'bedrooms' && v === 5 ? '5+' : String(v)));
  const { data, error, loading, reload } = useCatalogRead('/api/listings?' + qs, readListingPage, POLL);
  useEffect(() => {
    if (data && !data.listings.length && page > 1) setPage(Math.max(1, Math.ceil(data.total / data.per_page)));
  }, [data, page]);
  const { run, busy } = useAction();
  const [edit, setEdit] = useState<any | null>(null);
  const [open, setOpen] = useState<any | null>(null);
  const [url, setUrl] = useState('');
  const rows: any[] = data?.listings || [];
  const avail = rows.filter((l) => l.status === 'available').length;
  return (
    <>
      <PageTitle title={t('العقارات')} sub={t('إدارة المخزون: بيع، إيجار، حجز، متابعة')} extra={<Space wrap>
        <Space.Compact>
          {/* على الموبايل: الخانة + زرار «استيراد» (~100px) + هامش الصفحة لازم يدخلوا في عرض الشاشة */}
          <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder={t('رابط العقار من Property Finder أو Bayut')} style={{ width: 280, maxWidth: 'calc(100vw - 140px)' }} dir="ltr" />
          <Button icon={<LinkOutlined />} loading={busy} disabled={!url.trim()} onClick={() => run(() => api('/api/listings/import-url', { method: 'POST', body: { url: url.trim() } }), t('العقار اتستورد ✅'), () => { setUrl(''); reload(); })}>{t('استيراد')}</Button>
        </Space.Compact>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({})}>{t('عقار جديد')}</Button>
      </Space>} />
      <Err error={error} />
      {error && <Button onClick={() => reload()}>{t('إعادة المحاولة')}</Button>}
      {!error && <Kpis loading={loading && !data} items={[[t('إجمالي النتائج'), data?.total ?? '—'], [t('متاح في الصفحة'), avail], [t('للبيع في الصفحة'), rows.filter((l) => l.listing_type === 'sale').length], [t('للإيجار في الصفحة'), rows.filter((l) => l.listing_type === 'rent').length]]} />}
      <Space wrap style={{ marginBottom: 12 }}>
        <Input.Search allowClear value={draft} onChange={e => setDraft(e.target.value)} aria-label={t('دوّر بالعنوان أو المنطقة')} placeholder={t('دوّر بالعنوان أو المنطقة')} style={{ width: 240 }} onSearch={(q) => setF({ ...f, q })} />
        <Select allowClear value={f.listing_type} aria-label={t('بيع وإيجار')} placeholder={t('بيع وإيجار')} style={{ width: 130 }} options={[{ value: 'sale', label: t('بيع') }, { value: 'rent', label: t('إيجار') }]} onChange={(listing_type) => setF({ ...f, listing_type })} />
        <Select allowClear value={f.property_type} aria-label={t('نوع العقار')} placeholder={t('نوع العقار')} style={{ width: 140 }} options={opts(PROPERTY_TYPE)} onChange={(property_type) => setF({ ...f, property_type })} />
        <Select allowClear value={f.status} aria-label={t('الحالة')} placeholder={t('الحالة')} style={{ width: 140 }} options={opts(LISTING_STATUS)} onChange={(status) => setF({ ...f, status })} />
        <Select allowClear value={f.bedrooms} aria-label={t('الغرف')} placeholder={t('الغرف')} style={{ width: 110 }} options={[0, 1, 2, 3, 4, 5].map((n) => ({ value: n, label: n === 0 ? t('استوديو') : n === 5 ? '5+' : String(n) }))} onChange={(bedrooms) => setF({ ...f, bedrooms })} />
        <Button onClick={() => { setDraft(''); setF({}); }}>{t('مسح الفلاتر')}</Button>
        <Segmented aria-label={t('عرض العقارات')} value={view} onChange={(v) => setView(v as any)} options={[{ value: 'grid', icon: <AppstoreOutlined aria-label={t('بطاقات')} /> }, { value: 'table', icon: <TableOutlined aria-label={t('جدول')} /> }]} />
      </Space>
      {!error && (view === 'grid' ? (
        <List grid={{ gutter: 16, xs: 1, sm: 2, lg: 3, xl: 4 }} loading={loading && !data} dataSource={rows} renderItem={(l: any) => (
          <List.Item>
            <Card hoverable {...openCard(l.title || t('العقار'), () => setOpen(l))} cover={
              <div style={{ height: 160, background: 'var(--hover)', display: 'grid', placeItems: 'center', overflow: 'hidden' }}>
                {l.images?.[0] ? <img src={l.images[0]} alt="" style={{ width: '100%', height: 160, objectFit: 'cover' }} /> : <span style={{ fontSize: 40, opacity: 0.3 }}>🏠</span>}
              </div>}>
              <Space direction="vertical" size={4} style={{ width: '100%' }}>
                <Space wrap size={4}>
                  <Tag color={l.listing_type === 'sale' ? 'blue' : l.listing_type === 'rent' ? 'purple' : 'default'}>{listingKind(l.listing_type)}</Tag>
                  <Tag color={LISTING_STATUS[l.status]?.color}>{LISTING_STATUS[l.status]?.label || l.status}</Tag>
                </Space>
                <Typography.Text strong ellipsis>{l.title}</Typography.Text>
                <Typography.Text type="secondary" ellipsis>📍 {[l.location, l.city].filter(Boolean).join(t("، ")) || '—'}</Typography.Text>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <b>{quotePrice(l)}</b>
                  <span style={{ fontSize: 12, opacity: 0.7 }}>{PROPERTY_TYPE[l.property_type] || l.property_type} · {l.bedrooms ?? '—'} 🛏️</span>
                </div>
              </Space>
            </Card>
          </List.Item>
        )} />
      ) : (
        <Table rowKey="id" pagination={false} loading={loading && !data} dataSource={rows} scroll={{ x: 900 }} onRow={(r: any) => ({ onClick: () => setOpen(r), style: { cursor: 'pointer' } })}
          columns={[
            { title: t('العقار'), dataIndex: 'title', render: (title, row) => <Button type="link" onClick={e => { e.stopPropagation(); setOpen(row); }}>{title || t('العقار')}</Button> }, { title: t('النوع'), render: (_, r: any) => `${PROPERTY_TYPE[r.property_type] || r.property_type || '—'} · ${listingKind(r.listing_type)}` },
            { title: t('المكان'), render: (_, r: any) => [r.location, r.city].filter(Boolean).join(t("، ")) },
            { title: t('السعر'), render: (_,l:any) => quotePrice(l) }, { title: t('الغرف'), dataIndex: 'bedrooms' },
            { title: t('مصدر السعر'), render: (_,l:any) => priceEvidence(l) },
            { title: t('الحالة'), dataIndex: 'status', render: (v) => <Tag color={LISTING_STATUS[v]?.color}>{LISTING_STATUS[v]?.label || v}</Tag> },
            { title: t('المرجع'), dataIndex: 'reference_number' },
          ]} />
      ))}
      {data && <Pagination responsive hideOnSinglePage showSizeChanger={false} style={{ marginBlock: 16 }}
        current={page} pageSize={data.per_page} total={data.total} onChange={setPage} />}
      {edit && <ListingForm value={edit} onClose={() => setEdit(null)} onDone={reload} />}
      <ListingDrawer listing={open} onClose={() => setOpen(null)} onEdit={(l) => { setEdit(l); setOpen(null); }} onDeleted={() => { setOpen(null); reload(); }} />
    </>
  );
}

/** تفاصيل العقار — نفس الدرج من صفحة العقارات ومن الخريطة. */
function ListingDrawer({ listing: open, onClose, onEdit, onDeleted }: { listing: any | null; onClose: () => void; onEdit: (l: any) => void; onDeleted: () => void }) {
  const { me } = useMe();
  const { run } = useAction();
  return (
    <Drawer open={!!open} onClose={onClose} width={620} title={open?.title} extra={open && <Space>
      <Button icon={<EditOutlined />} onClick={() => onEdit(open)}>{t('تعديل')}</Button>
      {isManager(me) && <Popconfirm title={t('نمسح العقار؟')} okText={t('مسح')} cancelText={t('لأ')}
        onConfirm={() => run(() => api(`/api/listings/${open.id}`, { method: 'DELETE' }), t('اتمسح'), onDeleted)}>
        <Button danger icon={<DeleteOutlined />} /></Popconfirm>}
    </Space>}>
      {open && <>
        {!!open.images?.length && <Image.PreviewGroup><Space wrap style={{ marginBottom: 12 }}>{open.images.map((src: string) => <Image key={src} src={src} width={130} height={95} style={{ objectFit: 'cover', borderRadius: 8 }} />)}</Space></Image.PreviewGroup>}
        <Descriptions column={2} bordered size="small">
          <Descriptions.Item label={t('النوع')}>{listingKind(open.listing_type)}</Descriptions.Item>
          <Descriptions.Item label={t('الحالة')}><Tag color={LISTING_STATUS[open.status]?.color}>{LISTING_STATUS[open.status]?.label}</Tag></Descriptions.Item>
          <Descriptions.Item label={t('نوع العقار')}>{PROPERTY_TYPE[open.property_type] || open.property_type}</Descriptions.Item>
          <Descriptions.Item label={t('السعر')}>{quotePrice(open)}</Descriptions.Item>
          <Descriptions.Item label={t('المشروع المرتبط')}>{open.projects?.name || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('مصدر السعر')} span={2}>{priceEvidence(open) || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('الغرف')}>{open.bedrooms ?? '—'}</Descriptions.Item>
          <Descriptions.Item label={t('الحمامات')}>{open.bathrooms ?? '—'}</Descriptions.Item>
          <Descriptions.Item label={t('المساحة')}>{unitArea(open.area_sqft, open.area)}</Descriptions.Item>
          <Descriptions.Item label={t('الدور')}>{open.floor_number ?? '—'}</Descriptions.Item>
          <Descriptions.Item label={t('المكان')} span={2}>{[open.building_name, open.location, open.district, open.city].filter(Boolean).join(t("، ")) || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('المالك')}>{open.owners?.name || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('الموظف')}>{open.agents?.full_name || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('رقم التصريح')}>{open.permit_number || '—'}</Descriptions.Item>
          <Descriptions.Item label={t('المرجع')}>{open.reference_number || '—'}</Descriptions.Item>
        </Descriptions>
        {open.description && <Typography.Paragraph className="note-text" style={{ marginTop: 12 }}>{open.description}</Typography.Paragraph>}
        {open.video_url && <Button href={open.video_url} target="_blank">🎬 {t('فيديو العقار')}</Button>}
        {open.lat && open.lng && <MiniMap lat={open.lat} lng={open.lng} />}
      </>}
    </Drawer>
  );
}

/** كارت الخريطة: صورة + بيانات + زرار يفتح العقار. DOM مش HTML نصّي — العناوين جاية من البوابات. */
function popupNode(o: { img?: string; title: string; lines: string[]; tag?: string; tagColor?: string; cta?: string; onOpen?: () => void }) {
  const el = (tag: string, css: string, text?: string) => { const n = document.createElement(tag); n.style.cssText = css; if (text) n.textContent = text; return n; };
  const box = el('div', 'width:240px;direction:rtl;font-family:inherit;cursor:pointer');
  if (o.img) {
    const im = el('img', 'width:100%;height:130px;object-fit:cover;border-radius:8px;display:block;margin-bottom:8px') as HTMLImageElement;
    im.src = o.img; im.alt = ''; im.loading = 'lazy';
    box.appendChild(im);
  }
  if (o.tag) box.appendChild(el('span', `display:inline-block;font-size:11px;padding:1px 8px;border-radius:10px;color:#fff;background:${o.tagColor};margin-bottom:4px`, o.tag));
  box.appendChild(el('div', 'font-weight:700;font-size:13px;line-height:1.4;margin-bottom:4px', o.title));
  o.lines.filter(Boolean).forEach((x) => box.appendChild(el('div', 'font-size:12px;color:#555;line-height:1.5', x)));
  if (o.onOpen) {
    const btn = el('button', 'margin-top:8px;width:100%;padding:6px;border:0;border-radius:6px;background:#2563EB;color:#fff;font-weight:600;cursor:pointer', o.cta || t('فتح'));
    box.appendChild(btn);
    box.addEventListener('click', o.onOpen);
  }
  return box;
}

function MiniMap({ lat, lng }: { lat: number; lng: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const m = L.map(ref.current, { zoomAnimation: false }).setView([lat, lng], 15);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { attribution: '© OpenStreetMap' }).addTo(m);
    L.circleMarker([lat, lng], { radius: 9, color: '#2563EB' }).addTo(m);
    return () => { m.remove(); };
  }, [lat, lng]);
  return <div ref={ref} style={{ height: 260, borderRadius: 12, marginTop: 12 }} />;
}

function ListingForm({ value, onClose, onDone }: { value: any | null; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const owners = useApi<any>(value ? '/api/owners?per_page=500' : null);
  const projects = useApi<any>(value ? '/api/projects' : null);
  const [imgs, setImgs] = useState<string[]>(() => value?.images || []);
  const isEdit = !!value?.id;
  return (
    <Modal title={isEdit ? t('تعديل العقار') : t('عقار جديد')} open={!!value} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} width={760} destroyOnHidden
      onOk={() => form.submit()}>
      <Form form={form} layout="vertical" clearOnDestroy initialValues={{ listing_type: 'sale', status: 'available', property_type: 'apartment', ...value }} onFinish={(v) => run(() => api(isEdit ? `/api/listings/${value.id}` : '/api/listings', { method: isEdit ? 'PATCH' : 'POST', body: { ...v, images: imgs } }),
        isEdit ? t('اتعدّل ✅') : t('العقار اتضاف ✅'), () => { onDone(); onClose(); })}>
        <Form.Item name="title" label={t('عنوان العقار')} rules={[{ required: true }]}><Input /></Form.Item>
        <Err error={projects.error}/>
        <Form.Item name="project_id" label={t('المشروع المرتبط')}>
          <Select allowClear showSearch optionFilterProp="label" loading={projects.loading}
            options={(projects.data?.projects||[]).map((p:any)=>({value:p.id,label:p.name}))}/>
        </Form.Item>
        <Row gutter={12}>
          <Col xs={12} md={6}><Form.Item name="listing_type" label={t('النوع')}><Select options={[{ value: 'sale', label: t('بيع') }, { value: 'rent', label: t('إيجار') }]} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="property_type" label={t('نوع العقار')}><Select options={opts(PROPERTY_TYPE)} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="status" label={t('الحالة')}><Select options={opts(LISTING_STATUS)} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="price" label={t('السعر (د.إ)')} rules={[{ required: true }]}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={8} md={4}><Form.Item name="bedrooms" label={t('الغرف')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={8} md={4}><Form.Item name="bathrooms" label={t('الحمامات')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={8} md={4}><Form.Item name="area_sqft" label={t('المساحة sqft')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={8} md={4}><Form.Item name="floor_number" label={t('الدور')}><InputNumber style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={8} md={4}><Form.Item name="parking_spots" label={t('الباركنج')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={8} md={4}><Form.Item name="permit_number" label={t('رقم التصريح')}><Input /></Form.Item></Col>
          <Col xs={12} md={8}><Form.Item name="city" label={t('المدينة')}><Input /></Form.Item></Col>
          <Col xs={12} md={8}><Form.Item name="location" label={t('المنطقة')}><Input /></Form.Item></Col>
          <Col xs={12} md={8}><Form.Item name="building_name" label={t('المبنى')}><Input /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="lat" label={t('خط العرض')}><InputNumber style={{ width: '100%' }} step={0.0001} /></Form.Item></Col>
          <Col xs={12} md={6}><Form.Item name="lng" label={t('خط الطول')}><InputNumber style={{ width: '100%' }} step={0.0001} /></Form.Item></Col>
          <Col xs={24} md={12}><Form.Item name="owner_id" label={t('المالك')}><Select allowClear showSearch optionFilterProp="label" options={(owners.data?.owners || []).map((o: any) => ({ value: o.id, label: o.name }))} /></Form.Item></Col>
        </Row>
        <Form.Item name="video_url" label={t('رابط الفيديو')}><Input dir="ltr" /></Form.Item>
        <Form.Item name="description" label={t('الوصف')}><Input.TextArea autoSize={{ minRows: 3 }} /></Form.Item>
        <div style={{ marginBottom: 8 }}><b>{t('الصور')}</b></div>
        <Space wrap>
          {imgs.map((src) => <div key={src} style={{ position: 'relative' }}><Image src={src} width={90} height={70} style={{ objectFit: 'cover', borderRadius: 6 }} />
            <Button size="small" danger type="primary" icon={<DeleteOutlined />} style={{ position: 'absolute', top: 2, insetInlineEnd: 2 }} onClick={() => setImgs(imgs.filter((x) => x !== src))} /></div>)}
          <Upload multiple accept="image/*" showUploadList={false} beforeUpload={(file) => { run(async () => { const u = await uploadFile(file, 'listings'); if (u) setImgs((x) => [...x, u]); }); return false; }}>
            <Button icon={<UploadOutlined />} loading={busy}>{t('ارفع صور')}</Button>
          </Upload>
        </Space>
      </Form>
    </Modal>
  );
}

/* ═══════════════ الملّاك ═══════════════ */
const OWNER_TYPE: Record<string, string> = { individual: t('فرد'), company: t('شركة') };
export function OwnersPage() {
  const [q, setQ] = useState('');
  const { data, error, loading, reload } = useApi<any>(`/api/owners?per_page=500${q ? '&search=' + encodeURIComponent(q) : ''}`);
  const listings = useAllListings(true);
  const { run, busy } = useAction();
  const [edit, setEdit] = useState<any | null>(null);
  const [open, setOpen] = useState<any | null>(null);
  const [form] = Form.useForm();
  const count = (id: string) => !listings.data ? '—' : listings.data.listings.filter((l: any) => l.owner_id === id).length;
  return (
    <>
      <PageTitle title={t('الملّاك')} sub={t('ملاك العقارات وربطهم بالوحدات')} extra={<Space wrap>
        <Upload accept=".xlsx,.xls,.csv" showUploadList={false} beforeUpload={(file) => {
          run(async () => {
            const fd = new FormData(); fd.append('file', file);
            await apiUpload('/api/owners/import', fd);
          }, t('الاستيراد خلص ✅'), reload); return false;
        }}><Button icon={<UploadOutlined />} loading={busy}>{t('استيراد Excel')}</Button></Upload>
        <Button icon={<DownloadOutlined />} href="/api/owners/template">{t('نموذج Excel')}</Button>
        <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEdit({}); form.setFieldsValue({ type: 'individual', name: '', phone: '', email: '', company_name: '', notes: '' }); }}>{t('مالك جديد')}</Button>
      </Space>} />
      <Err error={error || listings.error} />
      {listings.error && <Button onClick={() => listings.reload()}>{t('تحديث العقارات')}</Button>}
      <Input.Search allowClear placeholder={t('دوّر بالاسم أو الرقم')} style={{ width: 260, marginBottom: 12 }} onSearch={setQ} />
      <Table rowKey="id" loading={loading} dataSource={data?.owners || []} scroll={{ x: 800 }} onRow={(r: any) => ({ onClick: (e) => { if (!(e.target as HTMLElement).closest('button')) setOpen(r); }, style: { cursor: 'pointer' } })}
        columns={[
          { title: t('الاسم'), dataIndex: 'name' }, { title: t('الموبايل'), dataIndex: 'phone', render: (v) => <span dir="ltr">{v}</span> },
          { title: t('الإيميل'), dataIndex: 'email' }, { title: t('النوع'), dataIndex: 'type', render: (v) => OWNER_TYPE[v] || v },
          { title: t('العقارات'), render: (_, r: any) => count(r.id) },
          {
            title: '', width: 90, render: (_, r: any) => <Space size={0}>
              <Button size="small" type="text" icon={<EditOutlined />} onClick={() => { setEdit(r); form.setFieldsValue(r); }} />
              <Popconfirm title={t('نمسح المالك؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/owners/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} /></Popconfirm>
            </Space>,
          },
        ]} />
      <Modal title={edit?.id ? t('تعديل المالك') : t('مالك جديد')} open={!!edit} onCancel={() => setEdit(null)} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={(v) => run(() => api(edit.id ? `/api/owners/${edit.id}` : '/api/owners', { method: edit.id ? 'PATCH' : 'POST', body: v }), t('اتحفظ ✅'), () => { setEdit(null); reload(); })}>
          <Form.Item name="name" label={t('الاسم')} rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="phone" label={t('الموبايل')}><Input dir="ltr" /></Form.Item>
          <Form.Item name="email" label={t('الإيميل')}><Input dir="ltr" /></Form.Item>
          <Form.Item name="type" label={t('النوع')}><Select options={opts(OWNER_TYPE)} /></Form.Item>
          <Form.Item name="company_name" label={t('اسم الشركة')}><Input /></Form.Item>
          <Form.Item name="notes" label={t('ملاحظات')}><Input.TextArea /></Form.Item>
        </Form>
      </Modal>
      <Drawer open={!!open} onClose={() => setOpen(null)} width={560} title={open?.name}>
        {open && <>
          <Descriptions column={1} bordered size="small">
            <Descriptions.Item label={t('الموبايل')}><span dir="ltr">{open.phone || '—'}</span></Descriptions.Item>
            <Descriptions.Item label={t('الإيميل')}>{open.email || '—'}</Descriptions.Item>
            <Descriptions.Item label={t('الشركة')}>{open.company_name || '—'}</Descriptions.Item>
            <Descriptions.Item label={t('ملاحظات')}>{open.notes || '—'}</Descriptions.Item>
          </Descriptions>
          <Typography.Title level={5} style={{ marginTop: 16 }}>{t('عقاراته')}</Typography.Title>
          <List loading={listings.loading} size="small" dataSource={(listings.data?.listings || []).filter((l: any) => l.owner_id === open.id)} locale={{ emptyText: listings.error || t('مفيش عقارات') }}
            renderItem={(l: any) => <List.Item><List.Item.Meta title={l.title} description={`${money(l.price)} · ${LISTING_STATUS[l.status]?.label || l.status}`} /></List.Item>} />
          <Typography.Title level={5} style={{ marginTop: 16 }}>{t('المستندات')}</Typography.Title>
          <Documents entityType="owner" entityId={open.id} />
        </>}
      </Drawer>
    </>
  );
}

/* ═══════════════ المشاريع (أوف بلان) ═══════════════ */
export function OffplanPage() {
  const [manual,setManual]=useState(false);
  if(!manual)return <OffplanCatalog onManual={()=>setManual(true)}/>;
  return <><Button onClick={()=>setManual(false)} style={{marginBottom:16}}>{t("العودة لكتالوج المشاريع")}</Button><ManualOffplanPage/></>;
}

function ManualOffplanPage() {
  const { me } = useMe();
  const { data, error, loading, reload } = useApi<any>('/api/offplan');
  const devs = useApi<any>('/api/developers');
  const [dev, setDev] = useState<string>();
  const [st, setSt] = useState<string>();
  const { run, busy } = useAction();
  const [edit, setEdit] = useState<any | null>(null);
  const [selected, setSelected] = useState<any | null>(null);
  const detail = useCatalogRead(selected ? '/api/offplan/' + encodeURIComponent(selected.id) : null, readProject);
  const open = detail.data;
  const [form] = Form.useForm();
  const rows = (data?.projects || []).filter((p: any) => (!dev || p.developer === dev) && (!st || p.status === st));
  const devNames = [...new Set((data?.projects || []).map((p: any) => p.developer).filter(Boolean))] as string[];
  return (
    <>
      <PageTitle title={t('المشاريع')} sub={t('مشاريع على الخريطة من المطورين')} extra={isManager(me) && <Button type="primary" icon={<PlusOutlined />} onClick={() => setEdit({})}>{t('مشروع جديد')}</Button>} />
      <Err error={error} />
      <Space wrap style={{ marginBottom: 12 }}>
        <Select allowClear showSearch placeholder={t('كل المطورين')} style={{ width: 200 }} options={devNames.map((n) => ({ value: n, label: n }))} onChange={setDev} />
        <Select allowClear placeholder={t('كل الحالات')} style={{ width: 150 }} options={opts(OFFPLAN_STATUS)} onChange={setSt} />
      </Space>
      <Row gutter={[16, 16]}>
        {loading && <Col span={24}><Spin /></Col>}
        {!error && !loading && !rows.length && <Col span={24}><Empty /></Col>}
        {rows.map((p: any) => (
          <Col xs={24} md={12} xl={8} key={p.id}>
            <Card hoverable {...openCard(t('فتح تفاصيل المشروع') + ' ' + p.name, () => setSelected(p))} cover={p.images?.[0] ? <img src={p.images[0]} alt="" style={{ height: 150, objectFit: 'cover' }} /> : undefined}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}><b>{p.name}</b><Tag color={OFFPLAN_STATUS[p.status]?.color}>{OFFPLAN_STATUS[p.status]?.label || p.status}</Tag></div>
              <div style={{ opacity: 0.7, marginTop: 4 }}>🏗️ {p.developer || '—'} · 📍 {p.location || p.city || '—'}</div>
              <div style={{ marginTop: 6 }}>{projectPrice(p.price_from, p.price_to)} {p.handover_date ? `· ${t('التسليم')} ${d(p.handover_date)}` : ''}</div>
              <div style={{ fontSize: 12, opacity: 0.7 }}>🏢 {unitCounts(p.total_units, p.sold_units)}</div>
            </Card>
          </Col>
        ))}
      </Row>
      <Modal destroyOnHidden title={edit?.id ? t('تعديل المشروع') : t('مشروع جديد')} open={!!edit} onCancel={() => setEdit(null)} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} width={680}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" preserve={false} clearOnDestroy initialValues={{status:'upcoming', ...edit, handover_date: edit?.handover_date ? dayjs(edit.handover_date) : undefined}} onFinish={(v) => run(() => api(edit.id ? `/api/offplan/${edit.id}` : '/api/offplan', {
          method: edit.id ? 'PATCH' : 'POST', body: { ...v, handover_date: v.handover_date ? dayjs(v.handover_date).format('YYYY-MM-DD') : null },
        }), t('اتحفظ ✅'), () => { setEdit(null); reload(); })}>
          <Row gutter={12}>
            <Col xs={24} sm={12}><Form.Item name="name" label={t('اسم المشروع')} rules={[{ required: true }]}><Input /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="developer" label={t('المطور')} rules={[{ required: true }]}><Select showSearch options={(devs.data?.developers || []).map((x: any) => ({ value: x.name, label: x.name }))} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="city" label={t('المدينة')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="location" label={t('المنطقة')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="status" label={t('الحالة')}><Select options={opts(OFFPLAN_STATUS)} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="price_from" label={t('السعر من')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="price_to" label={t('السعر لحد')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="handover_date" label={t('التسليم')}><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="total_units" label={t('عدد الوحدات')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="sold_units" label={t('المباع')}><InputNumber min={0} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12} md={8}><Form.Item name="brochure_url" label={t('رابط البروشور')}><Input dir="ltr" /></Form.Item></Col>
          </Row>
          <Form.Item name="description" label={t('الوصف')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
        </Form>
      </Modal>
      <Drawer open={!!selected} onClose={() => setSelected(null)} width={600} title={open?.name || selected?.name} extra={open && isManager(me) && <Space>
        <Button icon={<EditOutlined />} onClick={() => { setEdit(open); setSelected(null); }}>{t('تعديل')}</Button>
        <Popconfirm title={t('نمسح المشروع؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/offplan/${open.id}`, { method: 'DELETE' }), t('اتمسح'), () => { setSelected(null); reload(); })}>
          <Button danger icon={<DeleteOutlined />} /></Popconfirm>
      </Space>}>
        {detail.loading && <Spin />}
        {detail.error && <><Err error={t('تعذر تحميل تفاصيل المشروع')} /><Button onClick={() => detail.reload()}>{t('إعادة المحاولة')}</Button></>}
        {open && <>
          {!!open.images?.length && <Image.PreviewGroup><Space wrap style={{ marginBottom: 12 }}>{open.images.slice(0, 8).map((src: string) => <Image key={src} src={src} width={120} height={85} style={{ objectFit: 'cover', borderRadius: 8 }} />)}</Space></Image.PreviewGroup>}
          <Descriptions column={2} bordered size="small">
            <Descriptions.Item label={t('المطور')}>{open.developer}</Descriptions.Item>
            <Descriptions.Item label={t('الحالة')}>{OFFPLAN_STATUS[open.status]?.label}</Descriptions.Item>
            <Descriptions.Item label={t('المكان')} span={2}>{[open.location, open.city].filter(Boolean).join(t("، "))}</Descriptions.Item>
            <Descriptions.Item label={t('السعر')}>{projectPrice(open.price_from, open.price_to)}</Descriptions.Item>
            <Descriptions.Item label={t('التسليم')}>{d(open.handover_date)}</Descriptions.Item>
            <Descriptions.Item label={t('الوحدات')}>{unitCounts(open.total_units, open.sold_units)}</Descriptions.Item>
            <Descriptions.Item label={t('خطة الدفع')}>{typeof open.payment_plan === 'string' ? open.payment_plan : open.payment_plan && typeof open.payment_plan === 'object' ? Object.entries(open.payment_plan).map(([k, v]) => `${k}: ${v}`).join(' · ') : '—'}</Descriptions.Item>
          </Descriptions>
          {open.description && <Typography.Paragraph className="note-text" style={{ marginTop: 12 }}>{open.description}</Typography.Paragraph>}
          {open.brochure_url && <Button href={open.brochure_url} target="_blank" icon={<DownloadOutlined />}>{t('البروشور')}</Button>}
        </>}
      </Drawer>
    </>
  );
}

/* ═══════════════ دليل المطورين ═══════════════ */
function CommissionEditor({ developer, reload }: { developer: any; reload: () => Promise<void> }) {
  const initial = developer.default_commission_rate;
  const [draft, setDraft] = useState(String(initial ?? ''));
  const { run, busy } = useAction();
  const saving = useRef(false);
  const label = t('العمولة %') + ' · ' + developer.name;
  const normalized = draft.trim().replace(',', '.');
  const rate = Number(normalized);
  const valid = /^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)$/.test(normalized) && rate <= 100;
  const changed = initial == null || initial === '' || rate !== Number(initial);
  const save = async () => {
    if (!valid || !changed || saving.current) return;
    saving.current = true;
    try {
      await run(() => api('/api/developers/' + developer.id + '/commission-rate', {
        method: 'PATCH', body: { rate, default_commission_rate: rate },
      }), t('اتحفظت ✅'), reload);
    } finally {
      saving.current = false;
    }
  };
  return <Space.Compact>
    <Input size="small" inputMode="decimal" dir="ltr" value={draft} aria-label={label} disabled={busy}
      status={valid || draft === String(initial ?? '') ? undefined : 'error'}
      aria-invalid={!valid && draft !== String(initial ?? '')} style={{ width: 82 }}
      onChange={e => setDraft(e.target.value)} onPressEnter={save}
      onKeyDown={e => { if (e.key === 'Escape') setDraft(String(initial ?? '')); }} />
    <Button size="small" icon={<SaveOutlined />} aria-label={t('حفظ') + ' · ' + label}
      title={t('حفظ')} loading={busy} disabled={!valid || !changed} onClick={save} />
  </Space.Compact>;
}

export function DevelopersPage() {
  const { me } = useMe();const navigate=useNavigate();const [params,setParams]=useSearchParams();
  const { data, error, loading, reload } = useApi<any>('/api/developers');
  const offplan = useApi<any>('/api/offplan/catalog/developers');
  const [q, setQ] = useState('');
  const rows = (data?.developers || []).filter((x:any)=>(!params.get('developer')||String(x.id)===params.get('developer'))&&(!q||`${x.name} ${x.name_ar||''}`.toLowerCase().includes(q.toLowerCase())));
  const projCount = (n: string) => (offplan.data?.developers || []).find((p:any)=>p.name===n)?.project_count||0;
  return (
    <>
      <PageTitle title={t('دليل المطورين')} sub={t('{0} مطور', (data?.developers || []).length)} />
      <Err error={error||offplan.error} />{params.get('developer')&&<Button onClick={()=>{setParams({});setQ('');}} style={{marginBottom:12}}>{t("عرض كل المطورين")}</Button>}
      <Input.Search allowClear aria-label={t('دوّر باسم المطور')} placeholder={t('دوّر باسم المطور')} style={{ width: 260, marginBottom: 12 }} onChange={(e) => setQ(e.target.value)} />
      <Table rowKey="id" loading={loading} dataSource={rows} scroll={{ x: 800 }}
        columns={[
          { title: t('المطور'), render: (_, r: any) => <Space>{r.logo_url && <img src={r.logo_url} alt="" style={{ width: 28, height: 28, objectFit: 'contain' }} />}<span><b>{(isEn?r.name:r.name_ar||r.name)}</b>{!isEn&&r.name_ar&&<div>{r.name}</div>}</span></Space> },
          { title: t('المشاريع'), render: (_, r: any) => <Button type="link" onClick={()=>navigate('/offplan?developer='+encodeURIComponent(r.id))}>{t("عرض")}{' '}{projCount(r.name)} {' '}{t("مشروع")}</Button> },
          { title: t('الموبايل'), dataIndex: 'phone', render: (v) => <span dir="ltr">{v || '—'}</span> },
          { title: t('الموقع'), dataIndex: 'website', render: (v) => (v ? <a href={v} target="_blank" rel="noreferrer">{String(v).replace(/^https?:\/\//, '').slice(0, 30)}</a> : '—') },
          {
            title: t('العمولة %'), dataIndex: 'default_commission_rate', render: (v, r: any) => isManager(me)
              ? <CommissionEditor key={String(r.id) + ':' + String(v)} developer={r} reload={reload} />
              : (v ?? '—'),
          },
        ]} />
    </>
  );
}

/* ═══════════════ سيلز خارجي ═══════════════ */
export function ExternalSalesPage() {
  const { data, error, loading, reload } = useApi<any>('/api/external-sales');
  const { run, busy } = useAction();
  const [edit, setEdit] = useState<any | null>(null);
  const [form] = Form.useForm();
  return (
    <>
      <PageTitle title={t('سيلز خارجي')} sub={t('وسطاء من بره الشركة وتقسيم العمولة معاهم')}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => { setEdit({}); form.resetFields(); form.setFieldsValue({ sales_pct: 50, alsaeb_pct: 50 }); }}>{t('إضافة')}</Button>} />
      <Err error={error} />
      <Table rowKey="id" loading={loading} dataSource={data?.external_sales || []} scroll={{ x: 800 }}
        columns={[
          { title: t('الاسم'), dataIndex: 'name' }, { title: t('الموبايل'), dataIndex: 'phone', render: (v) => <span dir="ltr">{v}</span> },
          { title: t('الشركة'), dataIndex: 'company_name' }, { title: t('نسبته %'), dataIndex: 'sales_pct' }, { title: t('نسبة الصائب %'), dataIndex: 'alsaeb_pct' },
          {
            title: '', width: 90, render: (_, r: any) => <Space size={0}>
              <Button size="small" type="text" icon={<EditOutlined />} onClick={() => { setEdit(r); form.setFieldsValue(r); }} />
              <Popconfirm title={t('نمسحه؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/external-sales/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} /></Popconfirm>
            </Space>,
          },
        ]} />
      <Modal title={edit?.id ? t('تعديل') : t('سيلز خارجي جديد')} open={!!edit} onCancel={() => setEdit(null)} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy}
        onOk={() => form.submit()}>
        <Form form={form} layout="vertical" onFinish={(v) => run(() => api(edit.id ? `/api/external-sales/${edit.id}` : '/api/external-sales', { method: edit.id ? 'PATCH' : 'POST', body: v }), t('اتحفظ ✅'), () => { setEdit(null); reload(); })}>
          <Row gutter={12}>
            <Col xs={24} sm={12}><Form.Item name="name" label={t('الاسم')} rules={[{ required: true }]}><Input /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="phone" label={t('الموبايل')}><Input dir="ltr" /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="email" label={t('الإيميل')}><Input dir="ltr" /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="nationality" label={t('الجنسية')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="id_number" label={t('رقم الهوية')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="company_name" label={t('الشركة')}><Input /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="sales_pct" label={t('نسبته %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
            <Col xs={24} sm={12}><Form.Item name="alsaeb_pct" label={t('نسبة الصائب %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
          </Row>
          <Form.Item name="company_details" label={t('تفاصيل الشركة')}><Input.TextArea /></Form.Item>
          <Form.Item name="notes" label={t('ملاحظات')}><Input.TextArea /></Form.Item>
        </Form>
      </Modal>
    </>
  );
}

/* ═══════════════ الأرشيف والمستندات ═══════════════ */
const DOC_CAT: Record<string, string> = { documents: t('مستندات'), contracts: t('عقود'), listings: t('صور عقارات'), brochures: t('بروشورات'), imports: t('ملفات استيراد'), misc: t('أخرى') };
export function ArchivePage() {
  const [cat, setCat] = useState<string>();
  const [q, setQ] = useState('');
  const { data, error, loading, reload } = useApi<any>('/api/documents' + (cat ? '?category=' + cat : ''));
  const { run, busy } = useAction();
  const { message } = App.useApp();
  const rows = (data?.documents || []).filter((x: any) => !q || `${x.title} ${x.file_name}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <PageTitle title={t('الأرشيف والمستندات')} extra={<Upload showUploadList={false} beforeUpload={(file) => { run(() => uploadFile(file, cat || 'documents'), t('الملف اترفع ✅'), reload); return false; }}>
        <Button type="primary" icon={<UploadOutlined />} loading={busy}>{t('ارفع ملف')}</Button></Upload>} />
      <Err error={error} />
      <Space wrap style={{ marginBottom: 12 }}>
        <Input.Search allowClear placeholder={t('دوّر في الملفات')} style={{ width: 240 }} onChange={(e) => setQ(e.target.value)} />
        <Select allowClear placeholder={t('كل الفئات')} style={{ width: 160 }} options={opts(DOC_CAT)} onChange={setCat} />
      </Space>
      <Table rowKey="id" loading={loading} dataSource={rows} scroll={{ x: 800 }}
        columns={[
          { title: t('الملف'), render: (_, r: any) => <><b>{r.title || r.file_name}</b><div style={{ fontSize: 12, opacity: 0.6 }}>{r.file_name}</div></> },
          { title: t('الفئة'), dataIndex: 'category', render: (v) => DOC_CAT[v] || v },
          { title: t('رفعه'), render: (_, r: any) => r.employees?.full_name || '—' },
          { title: t('الحجم'), dataIndex: 'file_size', render: (v) => (v ? `${Math.round(v / 1024)} KB` : '—') },
          { title: t('اتضاف'), dataIndex: 'uploaded_at', render: ago },
          {
            title: '', width: 90, render: (_, r: any) => <Space size={0}>
              {(r.file_url || r.download_locked) && <Button size="small" type="text" icon={<DownloadOutlined />} onClick={() => downloadDocument(r, message)} />}
              <Popconfirm title={t('نمسح الملف؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/documents/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} /></Popconfirm>
            </Space>,
          },
        ]} />
    </>
  );
}

/* ═══════════════ الخريطة ═══════════════ */
export function MapPage() {
  const navigate=useNavigate();const [params]=useSearchParams();
  const listings=useAllListings(true, 'map'),offplan=useApi<any>('/api/offplan/catalog/map');
  const [open,setOpen]=useState<any|null>(null),[edit,setEdit]=useState<any|null>(null);
  const [show,setShow]=useState<'all'|'listings'|'offplan'>('offplan');const [type,setType]=useState<string>();
  const ref=useRef<HTMLDivElement>(null),map=useRef<L.Map|null>(null),layer=useRef<L.LayerGroup|null>(null);
  const navigation=useRef<ReturnType<typeof createProjectMap>|null>(null),framed=useRef<string|null>(null);
  const [tileStatus,setTileStatus]=useState<TileStatus>('ready');
  const pts=useMemo(()=>{
    const a=(show!=='offplan'?(listings.data?.listings||[]):[]).filter((l:any)=>l.lat&&l.lng&&(!type||l.listing_type===type)).map((l:any)=>({lat:Number(l.lat),lng:Number(l.lng),color:l.listing_type==='sale'?'#2563EB':l.listing_type==='rent'?'#9333EA':'#64748b',title:l.title||t("عقار"),count:1,onOpen:()=>setOpen(l),node:()=>popupNode({img:l.images?.[0],title:l.title||t("عقار"),tag:listingKind(l.listing_type),tagColor:'#2563EB',lines:[money(l.price),[l.location,l.city].filter(Boolean).join(t("، "))],cta:t("فتح العقار"),onOpen:()=>setOpen(l)})}));
    const groups=new Map<string,any[]>();
    for(const p of show!=='listings'?(offplan.data?.projects||[]):[]){const key=Number(p.lat)+':'+Number(p.lng);groups.set(key,[...(groups.get(key)||[]),p]);}
    const b=[...groups.values()].map(group=>{
      const p=group[0];
      return {lat:Number(p.lat),lng:Number(p.lng),color:'#F59E0B',count:group.length,projects:group,title:group.length===1?t("عرض ملخص مشروع {0}", (isEn?p.name:p.name_ar||p.name)):t("{0} مشاريع في هذا الموقع", group.length),node:()=>projectMapCard(group,id=>navigate('/offplan/'+encodeURIComponent(id)),params.get('project')||undefined)};
    });return [...a,...b];
  },[listings.data,offplan.data,show,type,navigate,params]);
  useEffect(()=>{
    if(!ref.current||map.current)return;
    navigation.current=createProjectMap(ref.current,setTileStatus);map.current=navigation.current.map;
    layer.current=L.layerGroup().addTo(map.current);
    return ()=>{navigation.current?.dispose();navigation.current=null;map.current=null;layer.current=null;framed.current=null;};
  },[]);
  useEffect(()=>{
    if(!layer.current)return;layer.current.clearLayers();
    const previews:(()=>void)[]=[];
    for(const p of pts){
      const isProject='projects' in p;
      const icon=L.divIcon({className:'project-map-marker',iconSize:[32,32],iconAnchor:[16,16],popupAnchor:[0,-14],html:'<span class="project-map-marker__dot"><svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor"><path d="M4 14V2h8v12M2 14h12M6 4h1m2 0h1M6 7h1m2 0h1M6 10h1m2 0h1M7 14v-2h2v2"/></svg>'+(p.count>1?'<span class="project-map-marker__count">'+p.count+'</span>':'')+'</span>'});
      const marker=isProject?L.marker([p.lat,p.lng],{icon,keyboard:true}).addTo(layer.current):L.circleMarker([p.lat,p.lng],{radius:7,weight:1.5,color:'#fff',fillColor:p.color,fillOpacity:.95}).addTo(layer.current);
      if(!isProject){const tip=document.createElement('span');tip.textContent=p.title;marker.bindTooltip(tip);}
      marker.bindPopup(()=>p.node(),{maxWidth:320,minWidth:240,className:isProject?'project-map-popup':'',autoPanPadding:[22,22]});
      marker.on('popupopen',()=>{const close=marker.getPopup()?.getElement()?.querySelector('.leaflet-popup-close-button');close?.setAttribute('aria-label',t('إغلاق'));close?.setAttribute('title',t('إغلاق'));});
      const element=marker.getElement();if(element){element.setAttribute('role','button');element.setAttribute('tabindex','0');element.setAttribute('aria-label',p.title);element.setAttribute('data-project-count',String(p.count));if(isProject)element.setAttribute('data-project-ids',p.projects.map((x:any)=>x.id).join(','));element.addEventListener('keydown',e=>{const key=(e as KeyboardEvent).key;if(key==='Enter'||key===' '){e.preventDefault();marker.openPopup();}});}
      if(isProject&&ref.current)previews.push(bindProjectMapPreview(marker as L.Marker,ref.current,()=>navigation.current?.canPreview()??false));
    }
    const focus=(offplan.data?.projects||[]).find((p:any)=>String(p.id)===params.get('project'));
    const viewKey=[show,type||'',params.get('project')||''].join(':');
    const ready=(show==='listings'||!!offplan.data)&&(show==='offplan'||!!listings.data);
    // Only frame a new filter/focused project. Background data must not undo a user's pan/zoom.
    if(ready&&pts.length&&map.current&&framed.current!==viewKey){
      if(focus)map.current.setView([Number(focus.lat),Number(focus.lng)],16,{animate:false});
      else map.current.fitBounds(L.latLngBounds(pts.map(p=>[p.lat,p.lng] as [number,number])),{padding:[30,30],maxZoom:14,animate:false});
      framed.current=viewKey;
    }
    return ()=>previews.forEach(dispose=>dispose());
  },[pts,params,offplan.data]);
  const mapped=pts.reduce((sum,p)=>sum+p.count,0),total=(show!=='offplan'?(listings.data?.listings||[]).length:0)+(show!=='listings'?(offplan.data?.total||0):0);
  const alternatives=useMemo(()=>tileStatus==='ready'?[]:pts.flatMap<{title:string;kind:string;open:()=>void}>(point=>
    'projects' in point ? point.projects.map((p:any)=>({
      title:(isEn?p.name:p.name_ar||p.name)||t('المشروع'),kind:t("مشاريع Off-plan"),
      open:()=>navigate('/offplan/'+encodeURIComponent(p.id)),
    })) : [{title:point.title,kind:t("عقار"),open:point.onOpen}]
  ),[tileStatus,pts,navigate]);
  const loadingResults=(show!=='listings'&&offplan.loading)||(show!=='offplan'&&listings.loading);
  return <>
    <PageTitle title={t("الخريطة")} sub={t("{0} عقار ومشروع ظاهر من {1}", mapped.toLocaleString(isEn?'en-AE':'ar-AE'), total.toLocaleString(isEn?'en-AE':'ar-AE'))} extra={<Space wrap><Segmented value={show} onChange={v=>setShow(v as any)} options={[{value:'all',label:t("الكل")},{value:'listings',label:t("العقارات")},{value:'offplan',label:t("مشاريع Off-plan")}]}/><Select allowClear placeholder={t("بيع وإيجار")} style={{width:130}} options={[{value:'sale',label:t("بيع")},{value:'rent',label:t("إيجار")}]} onChange={setType}/></Space>}/>
    <Err error={offplan.error||listings.error}/>
    {tileStatus!=='ready'&&<Card className="project-map-fallback">
      <div className="project-map-fallback__header">
        <span role="status">{tileStatus==='retrying'?t("جارٍ تحميل صور الخريطة…"):t("تعذّر تحميل بعض صور الخريطة. يمكنك فتح النتائج من القائمة.")}</span>
        <Button disabled={tileStatus==='retrying'} onClick={()=>navigation.current?.retryTiles()}>{t("إعادة تحميل صور الخريطة")}</Button>
      </div>
      <section aria-label={t("قائمة نتائج الخريطة")}>
        <List key={show+String(type)} size="small" dataSource={alternatives} loading={loadingResults}
          locale={{emptyText:loadingResults||offplan.error||listings.error?null:t("لا توجد نتائج")}}
          pagination={alternatives.length>5?{pageSize:5,simple:true,showSizeChanger:false}:false}
          renderItem={item=><List.Item><button type="button" className="project-map-fallback__result" onClick={item.open}>
            <Tag>{item.kind}</Tag> <bdi>{item.title}</bdi>
          </button></List.Item>}/>
      </section>
    </Card>}
    <Card className="project-map-shell" styles={{body:{padding:0}}}><div ref={ref} aria-label={t("خريطة العقارات وكل مشاريع Off-plan")} data-offplan-projects={offplan.data?.mapped||0} style={{height:'72vh',minHeight:420,borderRadius:12}}/></Card>
    <Typography.Paragraph style={{marginTop:12}}>{t("مرّر المؤشر فوق نقطة المشروع، أو المسها على الموبايل، لعرض صورته وسعره وموعد تسليمه. اضغط الكارت لفتح التفاصيل، واستخدم الأسهم لتصفح المشاريع في نفس الموقع.")}</Typography.Paragraph>
    {!!offplan.data?.missing_coordinates&&<Typography.Text type="secondary">{offplan.data.missing_coordinates} {' '}{t("مشروع لا توجد له إحداثيات؛ يظهر في كتالوج المشاريع.")}</Typography.Text>}
    <ListingDrawer listing={open} onClose={()=>setOpen(null)} onEdit={l=>{setEdit(l);setOpen(null);}} onDeleted={()=>{setOpen(null);listings.reload();}}/>
    <ListingForm value={edit} onClose={()=>setEdit(null)} onDone={listings.reload}/>
  </>;
}

/* ═══════════════ العروض ═══════════════ */
function OfferDetails({id, close}:{id:string; close:()=>void}) {
  const {data,loading,error}=useApi<any>('/api/offers/'+encodeURIComponent(id),[],{poll:POLL});
  const offer=data?.offer;
  const labels:Record<string,string>={available:t('متاح'),unavailable:t('غير متاح'),
    price_changed:t('السعر اتغيّر'),unverified:t('التوفر غير مؤكد')};
  return <Drawer open title={t('تفاصيل العرض')} onClose={close} width={560}>
    <Err error={error}/>
    {offer && <>
      <Typography.Title level={4}>{offer.title}</Typography.Title>
      <Typography.Paragraph>{offer.client_name} · {t('تاريخ حفظ العرض')} {d(offer.created_at)}</Typography.Paragraph>
      {!offer.can_share && <Alert type="warning" showIcon message={offer.expired?t('العرض منتهي'):t('راجع التوفر والسعر قبل الإرسال')}/>}
    </>}
    <List loading={loading} dataSource={offer?.items||[]} renderItem={(item:any)=>{
      const snap=item.snapshot||{};
      return <List.Item key={item.id}><Space direction="vertical" size={4}>
        <Space wrap><Typography.Text strong>{snap.title||snap.name}</Typography.Text>
          <Tag color={item.available&&!offer.expired?'green':'orange'}>{offer.expired?t('العرض منتهي'):labels[item.availability]||labels.unverified}</Tag>
        </Space>
        {snap.reference_number && <div>{t('رقم مرجع الوحدة')} · {snap.reference_number}</div>}
        <div>{item.is_offplan?t('سعر يبدأ من'):t('السعر')} · {quotePrice(snap)}</div>
        <Typography.Text type="secondary">{priceEvidence(snap)}</Typography.Text>
      </Space></List.Item>;
    }}/>
  </Drawer>;
}

export function OffersPage() {
  const { data, error, loading, reload } = useApi<any>('/api/offers', [], { poll: POLL });
  const { run, busy } = useAction();
  const { message, modal } = App.useApp();
  const [open, setOpen] = useState(false);
  const [detail,setDetail] = useState<string>();
  const rows: any[] = data?.offers || [];
  const send = async (o: any, channel:'whatsapp'|'link') => {
    await run(async () => {
      const r = await api<any>(`/api/offers/${o.id}/send`, { method:'POST', body:{channels:[channel]} });
      if(channel==='whatsapp') {
        if(r.sent?.includes('whatsapp')) message.success(t('العرض اتبعت ✅'));
      } else if(r.public_url) {
        try { await navigator.clipboard.writeText(r.public_url); message.success(t('رابط العرض اتنسخ')); }
        catch { modal.info({title:t('انسخ الرابط'),content:<Input readOnly dir="ltr" value={r.public_url} onFocus={e=>e.target.select()}/>}); }
      }
    });
    await reload();
  };
  return (
    <>
      <PageTitle title={t('العروض')} sub={t('اعمل عرض بمجموعة عقارات وابعته للعميل برابط يتتبّع فتحه')}
        extra={<Button type="primary" icon={<PlusOutlined />} onClick={() => setOpen(true)}>{t('عرض جديد')}</Button>} />
      <Err error={error} />
      <Kpis loading={loading && !data} items={[[t('كل العروض'), rows.length], [t('اتفتحت'), rows.filter((o) => o.view_count || o.first_viewed_at).length], [t('اتبعتت'), rows.filter((o) => o.sent_at).length]]} />
      <Table rowKey="id" loading={loading && !data} dataSource={rows} scroll={{ x: 900 }}
        columns={[
          { title: t('التاريخ'), dataIndex: 'created_at', render: d },
          { title: t('العنوان'), render: (_,r:any)=><Button type="link" onClick={()=>setDetail(r.id)}>{r.title||t('تفاصيل العرض')}</Button> },
          { title: t('العميل'), render: (_, r: any) => r.client_name || r.leads?.name || '—' },
          { title: t('العقارات'), render: (_, r: any) => <Space wrap>{r.items_count}
            {!r.can_share&&<Tag color="orange">{r.expired?t('العرض منتهي'):t('راجع التوفر والسعر قبل الإرسال')}</Tag>}</Space> },
          { title: t('الموظف'), render: (_, r: any) => r.agents?.full_name || '—' },
          { title: t('التتبّع'), render: (_, r: any) => (r.first_viewed_at || r.view_count ? <Tag color="green">{t('اتفتح {0} مرة', r.view_count || 1)}</Tag> : r.sent_at ? <Tag>{t('اتبعت')}</Tag> : <Tag color="gold">{t('مسودة')}</Tag>) },
          {
            title: '', width: 150, render: (_, r: any) => <Space size={0}>
              <Button size="small" type="text" disabled={busy||!r.can_share||!r.client_phone} icon={<SendOutlined />} title={t('ابعت واتساب')} onClick={() => send(r, 'whatsapp')} />
              <Button size="small" type="text" disabled={busy||!r.can_share} icon={<LinkOutlined />} title={t('نسخ رابط فقط')} onClick={() => send(r, 'link')} />
              <Popconfirm title={t('نمسح العرض؟')} okText={t('مسح')} cancelText={t('لأ')} onConfirm={() => run(() => api(`/api/offers/${r.id}`, { method: 'DELETE' }), t('اتمسح'), reload)}>
                <Button size="small" type="text" danger icon={<DeleteOutlined />} /></Popconfirm>
            </Space>,
          },
        ]} />
      {open&&<OfferForm open onClose={() => setOpen(false)} onDone={reload} />}
      {detail&&<OfferDetails key={detail} id={detail} close={()=>setDetail(undefined)}/>}
    </>
  );
}

function OfferForm({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [form] = Form.useForm();
  const { run, busy } = useAction();
  const [q, setQ] = useState('');
  const [term,setTerm]=useState('');
  useEffect(()=>{
    const timer=window.setTimeout(()=>setTerm(q.trim()),220);
    return ()=>window.clearTimeout(timer);
  },[q]);
  const listings = useCatalogRead(open ? '/api/listings?per_page=200&offerable=1&search='+encodeURIComponent(term) : null, readAllListings);
  const offplan = useApi<any>(open ? '/api/offplan?offerable=1' : null);
  const leads = useApi<any>(open ? '/api/leads?per_page=200' : null);
  const picked=Form.useWatch('listing_ids',form)||[];
  const projects=Form.useWatch('offplan_ids',form)||[];
  const versions=useRef<Record<string,string>>({});
  const remember=(id:string, option:any)=>{versions.current[id]=option.version;};
  const selected=picked.length+projects.length;
  const save=async (v:any)=>{
    const saved=await run(()=>api('/api/offers',{
      method:'POST',body:{...v,expected_versions:Object.fromEntries([...picked,...projects].map(id=>[id,versions.current[id]])),
        valid_until:v.valid_until?dayjs(v.valid_until).format('YYYY-MM-DD'):null},
    }),t('العرض اتعمل ✅'),()=>{onDone();onClose();});
    if(!saved){void listings.reload();void offplan.reload();}
  };
  return (
    <Modal title={t('عرض عقاري جديد')} open={open} onCancel={onClose} okText={t('حفظ')} cancelText={t('إلغاء')} confirmLoading={busy} width={760} destroyOnHidden
      okButtonProps={{disabled:!selected||selected>100}} onOk={()=>form.submit()}>
      <Err error={listings.error||offplan.error||leads.error}/>
      <Form form={form} layout="vertical" initialValues={{ listing_ids: [], offplan_ids: [] }} onFinish={save}>
        <Row gutter={12}>
          <Col xs={24} sm={12}><Form.Item name="title" label={t('عنوان العرض')} rules={[{ required: true }]}><Input /></Form.Item></Col>
          <Col xs={24} sm={12}><Form.Item name="lead_id" label={t('العميل (من الليدز)')}><Select allowClear showSearch optionFilterProp="label" options={(leads.data?.leads || []).map((l: any) => ({ value: l.id, label: `${l.name || '—'} · ${l.phone || ''}` }))}
            onChange={(id) => { const l = (leads.data?.leads || []).find((x: any) => x.id === id); if (l) form.setFieldsValue({ client_name: l.name, client_phone: l.phone, client_email: l.email }); }} /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="client_name" label={t('اسم العميل')}><Input /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="client_phone" label={t('موبايل العميل')}><Input dir="ltr" /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="client_email" label={t('إيميل العميل')}><Input dir="ltr" /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="discount_pct" label={t('خصم %')}><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="valid_until" label={t('صالح لحد')}><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
          <Col xs={24} sm={12} md={8}><Form.Item name="payment_plan" label={t('خطة الدفع')}><Input /></Form.Item></Col>
        </Row>
        <Form.Item name="note" label={t('رسالة للعميل')}><Input.TextArea autoSize={{ minRows: 2 }} /></Form.Item>
        <Typography.Paragraph type="secondary">{t('اختر عقار أو مشروع متاح بسعر محدد')} · {selected}/100</Typography.Paragraph>
        <Form.Item label={t('العقارات')} name="listing_ids">
          <Select mode="multiple" showSearch filterOption={false} allowClear onSearch={setQ} loading={listings.loading}
            onSelect={remember} maxCount={100-projects.length} placeholder={t('دوّر على عقار…')}
            options={(listings.data?.listings||[]).map((l:any)=>({value:l.id,version:l.updated_at,
              label:[l.reference_number,l.title,l.location,quotePrice(l),priceEvidence(l)].filter(Boolean).join(' · ')}))}/>
        </Form.Item>
        <Form.Item name="offplan_ids" label={t('مشاريع')}>
          <Select mode="multiple" showSearch optionFilterProp="label" allowClear loading={offplan.loading}
            onSelect={remember} maxCount={100-picked.length}
            options={(offplan.data?.projects||[]).map((p:any)=>({value:p.id,version:p.updated_at,
              label:[p.name,p.developer,t('سعر يبدأ من')+' '+quotePrice(p),priceEvidence(p)].filter(Boolean).join(' · ')}))}/>
        </Form.Item>
      </Form>
    </Modal>
  );
}
