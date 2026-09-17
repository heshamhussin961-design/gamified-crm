-- ═══════════════════════════════════════════════════════════════
--  مؤشر أسعار السوق — عشان «لقطة» تبقى رقم مش رأي
-- ═══════════════════════════════════════════════════════════════
--
--  وسيط السعر للقدم المربع لكل (منطقة × عدد غرف × نوع × إيجار/بيع)،
--  متحسوب من إعلانات السوق المعروضة (scripts/pf_market_index.py).
--
--  ⚠️ **أسعار طلب مش أسعار تعاقد.** المقارنة بتقول «أرخص من المعروض
--  في نفس المنطقة»، مش «أرخص من اللي بيتباع فعلاً». أي رد للعميل لازم
--  يقولها بالشكل ده.
--
--  ⚠️ العينة بتقدم: الجدول بيتكتب من الأول كل مرة، و`sampled_at`
--  بتقول آخر مرة اتحدّث فيها. مؤشر عمره شهر مايتبنيش عليه كلام.

CREATE TABLE IF NOT EXISTS market_index (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  area_id       int  NOT NULL,
  area_name     text NOT NULL,
  city          text,
  listing_type  text NOT NULL CHECK (listing_type IN ('sale', 'rent')),
  bedrooms      int  NOT NULL,           -- 0 = استوديو
  property_type text NOT NULL,
  sample_size   int  NOT NULL,
  market_total  int,                     -- إجمالي المعروض في المنطقة وقت السحب
  median_ppsf   numeric(12,4) NOT NULL,  -- وسيط السعر للقدم
  p25_ppsf      numeric(12,4),
  p75_ppsf      numeric(12,4),
  median_price  numeric(15,2),
  sampled_at    timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_market_index_key
  ON market_index (area_id, listing_type, bedrooms, property_type);

GRANT SELECT, INSERT, UPDATE, DELETE ON market_index TO alsaeb_api;
