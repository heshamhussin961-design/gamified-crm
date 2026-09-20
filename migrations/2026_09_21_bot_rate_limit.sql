-- ═══════════════════════════════════════════════════════════════
--  سقف استهلاك لكل رقم واتساب
-- ═══════════════════════════════════════════════════════════════
--
-- ⚠️ المشكلة اللي بيحلها: مكانش فيه أي كبح على الرسايل الواردة.
-- كل رسالة بتكلّف ≈١٠–١٢ ألف توكن إدخال (برومبت يوسف ٧٩٠٠ حرف +
-- ٢٠ رسالة تاريخ + العقارات). يعني حد معاه رقم الشركة يبعت ٥٠٠
-- رسالة = ٦ مليون توكن من غير ما حاجة توقفه. ومش لازم يكون
-- مهاجم — لوب في نظام تاني بيعمل نفس الحاجة.
--
-- ⚠️ ليه جدول جديد مش `rate_limit_log`: ده `employee_id UUID`
-- عليه مفتاح أجنبي لـ`employees`. رقم عميل مش موظف.

CREATE TABLE IF NOT EXISTS bot_rate_log (
    id         BIGSERIAL PRIMARY KEY,
    phone      TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_bot_rate_phone_time
    ON bot_rate_log (phone, created_at DESC);


-- بيرجّع TRUE لو مسموح، وFALSE لو الرقم عدّى السقف.
-- بيسجّل المحاولة **دايماً** — عشان من يعدّي السقف مايقدرش يفضّي
-- العدّاد بإنه يستنى، والنافذة بتتحرك معاه.
CREATE OR REPLACE FUNCTION check_bot_rate_limit(
    p_phone        TEXT,
    p_max_per_min  INT DEFAULT 8,
    p_max_per_hour INT DEFAULT 60
) RETURNS BOOLEAN AS $$
DECLARE
    v_min  INT;
    v_hour INT;
BEGIN
    IF p_phone IS NULL OR length(trim(p_phone)) = 0 THEN
        RETURN TRUE;               -- مفيش رقم نحاسب عليه
    END IF;

    SELECT count(*) INTO v_min  FROM bot_rate_log
     WHERE phone = p_phone AND created_at > now() - interval '1 minute';

    SELECT count(*) INTO v_hour FROM bot_rate_log
     WHERE phone = p_phone AND created_at > now() - interval '1 hour';

    INSERT INTO bot_rate_log (phone) VALUES (p_phone);

    RETURN (v_min < p_max_per_min) AND (v_hour < p_max_per_hour);
END;
$$ LANGUAGE plpgsql;


-- تنضيف: الجدول ده بيكبر بسرعة وماينفعش يفضل للأبد.
CREATE OR REPLACE FUNCTION cleanup_bot_rate_log(p_keep_hours INT DEFAULT 26)
RETURNS INT AS $$
DECLARE v_deleted INT;
BEGIN
    DELETE FROM bot_rate_log
     WHERE created_at < now() - (p_keep_hours || ' hours')::interval;
    GET DIAGNOSTICS v_deleted = ROW_COUNT;
    RETURN v_deleted;
END;
$$ LANGUAGE plpgsql;
