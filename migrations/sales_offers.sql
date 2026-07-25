-- ============================================================
-- نظام عروض العقارات (Sales Offers)
-- عرض واحد = مجموعة عقارات تتبعت لعميل بلينك عام + PDF
-- آمن لإعادة التشغيل (idempotent).
-- ============================================================

CREATE TABLE IF NOT EXISTS offers (
  id              uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at      timestamptz DEFAULT now(),
  updated_at      timestamptz DEFAULT now(),
  token           text UNIQUE NOT NULL,          -- اللينك العام
  title           text,
  lead_id         uuid REFERENCES leads(id) ON DELETE SET NULL,
  agent_id        uuid REFERENCES employees(id) ON DELETE SET NULL,
  client_name     text,
  client_phone    text,
  client_email    text,
  note            text,                          -- رسالة من الموظف للعميل
  discount_pct    numeric(5,2) DEFAULT 0,
  discount_note   text,
  payment_plan    jsonb DEFAULT '[]',            -- [{label, pct, amount, due}]
  valid_until     date,
  status          text DEFAULT 'draft',          -- draft | sent | viewed | responded | expired
  sent_at         timestamptz,
  sent_via        text,                          -- whatsapp | email | link
  first_viewed_at timestamptz,
  last_viewed_at  timestamptz,
  view_count      int DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_offers_token ON offers(token);
CREATE INDEX IF NOT EXISTS idx_offers_agent ON offers(agent_id);
CREATE INDEX IF NOT EXISTS idx_offers_lead ON offers(lead_id);
CREATE INDEX IF NOT EXISTS idx_offers_status ON offers(status);

CREATE TABLE IF NOT EXISTS offer_items (
  id              uuid DEFAULT gen_random_uuid() PRIMARY KEY,
  created_at      timestamptz DEFAULT now(),
  offer_id        uuid NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
  listing_id      uuid REFERENCES listings(id) ON DELETE SET NULL,
  offplan_id      uuid REFERENCES offplan_projects(id) ON DELETE SET NULL,
  -- لقطة من بيانات العقار وقت إنشاء العرض (عشان العرض ما يتغيّرش لو العقار اتعدّل)
  snapshot        jsonb DEFAULT '{}',
  custom_price    numeric(15,2),                 -- سعر خاص للعميل (اختياري)
  sort_order      int DEFAULT 0,
  client_response text,                          -- interested | rejected | null
  responded_at    timestamptz,
  client_comment  text
);
CREATE INDEX IF NOT EXISTS idx_offer_items_offer ON offer_items(offer_id);
