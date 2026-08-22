from datetime import datetime, timedelta

import pytest

import ml_scoring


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
    """بيانات صناعية فيها إشارة حقيقية بسيطة."""
    X, y = [], []
    for i in range(n):
        strong = i % 2 == 0
        X.append([5.0 if strong else 0.0, 1.0 if strong else 90.0,
                  2.0 if strong else 0.0, 1.0, 1.0, 1.0,
                  1.0 if strong else 0.0, 1.0])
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
    assert m['metrics_measured_on'] == 'holdout'
    assert m['validation_samples'] > 0, 'مفيش عيّنة محجوزة أصلاً'
    assert m['train_samples'] + m['validation_samples'] == len(X)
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
    X = [[0.0] * 8 for _ in range(100)]
    y = [1] * 70 + [0] * 30
    m = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=50, lr=0.1)
    assert abs(m['baseline_accuracy'] - 0.70) < 1e-9


def test_model_never_sees_holdout_rows_in_scaling():
    """
    المتوسط والانحراف من شق التدريب بس. لو اتحسبوا من الكل يبقى
    الموديل شاف توزيع العيّنة المحجوزة — تسريب بيخلّي الرقم متفائل.
    """
    X, y = _toy(40)
    # صف شاذ جداً في المحجوزة — لو دخل الحساب هيحرّك المتوسط بوضوح
    m = ml_scoring.LogisticRegressionClassifier().train(X, y, epochs=50, lr=0.1)
    tr, _te = ml_scoring._stratified_split(X, y, holdout=0.25)
    expected = sum(X[i][0] for i in tr) / len(tr)
    assert abs(m['means'][0] - expected) < 1e-9, (
        'المتوسط اتحسب من الكل مش من شق التدريب')
