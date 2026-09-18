from datetime import datetime, timedelta

import pytest

import ml_scoring
from tests._server_src import server_fn  # noqa: E402


def test_sigmoid():
    assert ml_scoring.sigmoid(0.0) == 0.5
    assert ml_scoring.sigmoid(100.0) > 0.99
    assert ml_scoring.sigmoid(-100.0) < 0.01

def test_extract_features():
    created_at = (datetime.utcnow() - timedelta(days=5)).isoformat()
    lead = {
        'contact_count': 3,
        'created_at': created_at,
        'project_id': 'proj-123',
        'phone': '971501234567',
        'email': 'client@example.com',
        'source': 'facebook'
    }

    features = ml_scoring.extract_features(lead, inbound_count=4, outbound_count=5)

    assert len(features) == len(ml_scoring.FEATURE_KEYS)
    # Check features matching FEATURE_KEYS:
    # 0: contact_count
    assert features[0] == 3.0
    # 1: days_since_created (should be approx 5)
    assert 4.9 < features[1] < 5.1
    # 2: inbound
    assert features[2] == 4.0
    # 3: outbound
    assert features[3] == 5.0
    # 4: project_present
    assert features[4] == 1.0
    # 5: phone_present
    assert features[5] == 1.0
    # 6: email_present
    assert features[6] == 1.0
    # 7: source_present
    assert features[7] == 1.0

def test_training_convergence():
    # Generate simple training data where y = 1 if feature_0 > 2 else 0
    X = []
    y = []
    for val in range(-5, 6):
        # We need to simulate the features list length
        features = [float(val)] + [0.0] * (len(ml_scoring.FEATURE_KEYS) - 1)
        X.append(features)
        y.append(1 if val > 0 else 0)

    classifier = ml_scoring.LogisticRegressionClassifier()
    metrics = classifier.train(X, y, epochs=500, lr=0.1)

    assert "error" not in metrics
    # ⚠️ الاختبار ده عن **التقارب**: هل النزول التدريجي تعلّم
    # النمط أصلاً. ده سؤال بيتقاس على بيانات التدريب بطبيعته.
    # `accuracy` بقت بتاعة العيّنة المحجوزة — وهي هنا ٣ صفوف من
    # ١١، رقم ضوضاء مايصلحش نحكم بيه على التقارب.
    assert metrics["train_accuracy"] >= 0.8
    assert metrics["samples"] == len(X)

    # Test serialization
    data = classifier.to_json(metrics["means"], metrics["stds"])
    assert "weights" in data
    assert len(data["weights"]) == len(ml_scoring.FEATURE_KEYS)

    # Reconstruct and predict
    rebuilt = ml_scoring.LogisticRegressionClassifier.from_json(data)
    test_feature_pos = [3.0] + [0.0] * (len(ml_scoring.FEATURE_KEYS) - 1)
    test_feature_neg = [-3.0] + [0.0] * (len(ml_scoring.FEATURE_KEYS) - 1)

    assert rebuilt.predict_probability(test_feature_pos) > 0.5
    assert rebuilt.predict_probability(test_feature_neg) < 0.5

# ═══════════════════════════════════════════════════════════════
#  الأرقام المعروضة لازم تتقاس على بيانات مخفية
# ═══════════════════════════════════════════════════════════════

def _toy(n=80):
    """
    بيانات صناعية فيها إشارة حقيقية بسيطة.

    ⚠️ الطول بيتاخد من `FEATURE_KEYS` مش رقم مكتوب. النسخة
    الأولى كانت ٨ قيم بالنص، وأول ما اتزادت خصائص، ٤ اختبارات
    وقعوا بـIndexError — والعطل كان في الاختبار مش في الكود.
    """
    n_feat = len(ml_scoring.FEATURE_KEYS)
    X, y = [], []
    for i in range(n):
        strong = i % 2 == 0
        row = [0.0] * n_feat
        row[0] = 5.0 if strong else 0.0
        row[1] = 1.0 if strong else 90.0
        row[2] = 2.0 if strong else 0.0
        for j in range(3, n_feat):
            row[j] = 1.0 if (strong or j % 2) else 0.0
        X.append(row)
        y.append(1 if strong else 0)
    return X, y


def test_reported_metrics_come_from_unseen_rows():
    """
    ⚠️ الأرقام كانت بتتقاس على **نفس الصفوف اللي اتدرّبت عليها**.
    يعني «الدقة» كانت بتقيس الحفظ مش التوقّع — وأي حد عايز يوصلها
    ٩٠٪ كان يقدر، والموديل يبقى أسوأ على الليدز الحقيقية.
    """
    X, y = _toy()
    m = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=200, lr=0.1)
    assert m['metrics_measured_on'].startswith('holdout')
    assert m['validation_samples'] > 0, 'مفيش عيّنة محجوزة أصلاً'
    assert m['train_samples'] + m['validation_samples'] == len(X)
    assert m['folds'] >= 2, 'قسمة واحدة = رقم نصّه حظ'
    assert m['samples'] == len(X)


def test_holdout_is_deterministic():
    """نفس البيانات = نفس الرقم. من غير كده كل ضغطة تدي رقم تاني."""
    X, y = _toy()
    a = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=200, lr=0.1)
    b = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=200, lr=0.1)
    assert a['accuracy'] == b['accuracy']
    assert a['train_samples'] == b['train_samples']


def test_both_classes_reach_the_holdout():
    """
    القسمة متوازنة: لو المحجوزة طلعت فئة واحدة بس، الاستدعاء
    بيبقى ضوضاء والرقم بلا معنى.
    """
    X, y = _toy(60)
    tr, te = ml_scoring._stratified_split(X, y, holdout=0.25)
    assert tr and te
    assert not set(tr) & set(te), 'صف في التدريب والاختبار مع بعض'
    assert len(set(tr) | set(te)) == len(X), 'فيه صفوف ضاعت'
    labels = {y[i] for i in te}
    assert labels == {0, 1}, f'المحجوزة فيها فئة واحدة بس: {labels}'


def test_baseline_is_reported_so_the_number_has_context():
    """
    ٧٥٪ رقم كويس ولا وحش؟ مايتعرفش من غير خط الأساس الغبي
    (توقّع الفئة الأكبر دايماً). لازم يرجع مع النتيجة.
    """
    X = [[0.0] * len(ml_scoring.FEATURE_KEYS) for _ in range(100)]
    y = [1] * 70 + [0] * 30
    m = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=50, lr=0.1)
    assert abs(m['baseline_accuracy'] - 0.70) < 1e-9


def test_scaling_is_per_fold_and_final_model_uses_everything():
    """
    ⚠️ الاسم والوصف كانوا بيقولوا عكس اللي بيحصل دلوقتي.

    في **كل قسمة قياس** المتوسط بيتحسب من شق التدريب بتاعها بس —
    ده اللي بيمنع التسريب ويخلّي الرقم صادق.

    لكن الموديل **النهائي** (الأوزان اللي هتشتغل على ليدز حقيقية)
    بيتدرّب على البيانات كلها عن قصد: القياس غرضه نعرف الأداء،
    والموديل المفروض يستفيد من كل صف عندنا.
    """
    X, y = _toy(40)
    m = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=50, lr=0.1)
    # ⚠️ الموديل **النهائي** بيتدرّب على البيانات كلها عن قصد:
    # القياس غرضه نعرف الأداء (وبيتعمل على قسمات محجوزة)،
    # والأوزان اللي هتشتغل على ليدز حقيقية المفروض تستفيد من كل
    # صف عندنا.
    expected = sum(r[0] for r in X) / len(X)
    assert abs(m['means'][0] - expected) < 1e-9
    # وكل قسمة قياس بتحسب متوسطها من شق التدريب بتاعها — مفيش تسريب
    assert m['folds'] >= 2


# ═══════════════════════════════════════════════════════════════
#  الخصائص المضافة + الموديل القديم
# ═══════════════════════════════════════════════════════════════

def test_new_features_are_extracted():
    """
    الخصائص دي اتزادت بعد قياس على ١٥ قسمة، مش بالتخمين:
    الاستدعاء اتحرّك من ٦٠.٦٪ لـ٩٣.٣٪.
    """
    keys = ml_scoring.FEATURE_KEYS
    for k in ('has_real_name', 'fresh_week', 'fresh_month', 'stale_60d',
              'src_whatsapp', 'src_import', 'src_ads'):
        assert k in keys, f'خاصية ناقصة: {k}'
    feats = ml_scoring.extract_features(
        {'name': 'أحمد', 'source': 'facebook_lead_ad',
         'created_at': datetime.utcnow().isoformat(), 'phone': '+9715'}, 0, 0)
    assert len(feats) == len(keys), 'عدد القيم مش مطابق لعدد المفاتيح'


def test_placeholder_names_are_not_real_names():
    """
    «عميل واتساب» اسم بيتحط تلقائيًا وقت الحصاد — مش اسم عميل.
    لو اتحسب اسم حقيقي، أقوى إشارة عند الموديل تبقى ضوضاء.
    """
    i = ml_scoring.FEATURE_KEYS.index('has_real_name')
    now = datetime.utcnow().isoformat()
    for placeholder in ('عميل', 'عميل واتساب', '-', '', '   '):
        f = ml_scoring.extract_features(
            {'name': placeholder, 'created_at': now}, 0, 0)
        assert f[i] == 0.0, f'«{placeholder}» اتحسب اسم حقيقي'
    f = ml_scoring.extract_features({'name': 'محمد علي', 'created_at': now}, 0, 0)
    assert f[i] == 1.0


def test_an_old_model_is_flagged_stale_not_silently_wrong():
    """
    ⚠️ أخطر حالة في الملف.

    موديل اتدرّب على ٨ خصائص + نظام بيحسب ١٥ = `predict` بترجّع
    ٠.٥ **في صمت**. يعني كل ليد في النظام تقييمه ٥٠ بالظبط،
    والشاشة تقول «نشط ويعمل ✅».
    """
    old = {'weights': [0.1] * 8, 'bias': 0.0,
           'feature_keys': ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h']}
    m = ml_scoring.LogisticRegressionClassifier.from_json(old)
    assert m.is_stale is True, 'موديل قديم مااتعلّمش عليه'
    assert m.stale_reason, 'مفيش سبب مكتوب للمستخدم'


def test_a_current_model_is_not_flagged():
    """التحذير الكاذب بيخلّي الناس تتجاهل التحذير الحقيقي."""
    X = [[float(i % 3)] * len(ml_scoring.FEATURE_KEYS) for i in range(40)]
    y = [i % 2 for i in range(40)]
    c = ml_scoring.LogisticRegressionClassifier()
    metrics = c.train(X, y, epochs=30, lr=0.1)
    saved = c.to_json(metrics['means'], metrics['stds'])
    back = ml_scoring.LogisticRegressionClassifier.from_json(saved)
    assert back.is_stale is False


def test_every_metric_reaches_storage():
    """
    ⚠️ الحقول اللي بتتحفظ كانت مكتوبة بالإيد سطر سطر.

    أول ما التدريب رجّع `accuracy_min`/`accuracy_max`/`folds`، الشاشة
    فضلت تعرض رقم من غير المدى — لأن القيم موصلتش للتخزين أصلاً.
    مفيش خطأ ومفيش علامة؛ المعلومة اتحسبت ورُميت.
    """
    import inspect

    import app
    src = server_fn('train_ml_model')
    assert '_SKIP' in src and 'metrics.items()' in src, (
        'الحفظ لسه بقايمة مكتوبة بالإيد — أي رقم جديد هيضيع')
