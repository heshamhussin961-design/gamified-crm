"""
🤖 ML Scoring Module — Pure Python Logistic Regression
Includes Stochastic Gradient Descent training, validation, and feature extraction.
Zero heavy dependencies (numpy/scikit-learn) required.
"""

import logging
import math
from datetime import datetime

logger = logging.getLogger(__name__)

# Feature keys for the model
FEATURE_KEYS = [
    'contact_count',
    'days_since_created',
    'inbound_messages_count',
    'outbound_messages_count',
    'project_present',
    'phone_present',
    'email_present',
    'source_present',
    # ══════════════════════════════════════════════════════════
    #  الخصائص اللي اتزادت بعد قياس
    # ══════════════════════════════════════════════════════════
    #
    # ⚠️ مااتزادتش بالتخمين. اتقاست على **١٥ قسمة مختلفة** —
    # قسمة واحدة معناها ٥٧ صف، ورقم من ٥٧ صف بيتحرّك بالحظ
    # (أول قياس طلّع ٨٧.٧٪ والمتوسط الحقيقي ٨٠.٧٪).
    #
    #   الحالي:  دقة ٧٦.٣٪ · F1 ٦٦.٣٪ · استدعاء ٦٠.٦٪
    #   بعدها:   دقة ٨٠.٧٪ · F1 ٧٩.٠٪ · استدعاء ٩٣.٣٪
    #
    # المكسب الحقيقي في **الاستدعاء**: كان بيفوّت ٤ من كل ١٠
    # عملاء كويسين، بقى بيمسك ٩ من ١٠. ودي كانت أسوأ حاجة فيه.
    #
    # وكل خاصية منهم معروفة **وقت وصول الليد** — مش نتيجة شغل
    # حصل عليه بعدين. لو خاصية بتتملّى بعد ما الموظف يشتغل، تبقى
    # بتتنبّأ بالماضي والرقم يطلع عالي وهمي.
    'has_real_name',      # اسم حقيقي مقابل «عميل» / «عميل واتساب»
    'fresh_week',         # عمره أسبوع أو أقل
    'fresh_month',        # عمره شهر أو أقل
    'stale_60d',          # عدّى شهرين
    'src_whatsapp',
    'src_import',
    'src_ads',
]

# الأسامي دي معناها «مفيش اسم» — بتتحط تلقائيًا وقت الحصاد
# والاستيراد. وجود اسم حقيقي أقوى إشارة عند الموديل.
_PLACEHOLDER_NAMES = ('عميل', 'عميل واتساب', 'lead', 'client',
                      '-', '—', '.', 'unknown', 'غير معروف')

def sigmoid(z: float) -> float:
    """Standard sigmoid activation function."""
    try:
        if z < -500:
            return 0.0
        if z > 500:
            return 1.0
        return 1.0 / (1.0 + math.exp(-z))
    except OverflowError:
        return 0.0 if z < 0 else 1.0

def extract_features(lead: dict, inbound_count: int = 0, outbound_count: int = 0) -> list:
    """
    Extract numerical features from a lead record and message counts.
    Returns a list of floats matching FEATURE_KEYS.
    """
    # 1. Contact Count
    contact_count = float(lead.get('contact_count') or 0)

    # 2. Days since creation
    created_at_str = lead.get('created_at')
    days_since_created = 0.0
    if created_at_str:
        try:
            # Parse datetime string
            # Handle formats like "2026-06-04T16:16:30.123+00:00" or simple iso
            clean_date = created_at_str.split('+')[0].split('Z')[0]
            if '.' in clean_date:
                dt = datetime.strptime(clean_date, "%Y-%m-%dT%H:%M:%S.%f")
            else:
                dt = datetime.strptime(clean_date, "%Y-%m-%dT%H:%M:%S")
            days_since_created = max(0.1, (datetime.utcnow() - dt).days + ((datetime.utcnow() - dt).seconds / 86400.0))
        except Exception:
            days_since_created = 1.0

    # 3. Message Counts
    inbound = float(inbound_count)
    outbound = float(outbound_count)

    # 4. Presence binary indicators
    project_present = 1.0 if lead.get('project_id') else 0.0
    phone_present = 1.0 if lead.get('phone') or lead.get('phone_clean') else 0.0
    email_present = 1.0 if lead.get('email') else 0.0
    source_present = 1.0 if lead.get('source') else 0.0

    # ── الخصائص المضافة ──
    name = str(lead.get('name') or '').strip()
    has_real_name = 1.0 if (name and name.lower()
                            not in _PLACEHOLDER_NAMES) else 0.0

    d = days_since_created
    fresh_week = 1.0 if d <= 7 else 0.0
    fresh_month = 1.0 if d <= 30 else 0.0
    stale_60d = 1.0 if d > 60 else 0.0

    src = str(lead.get('source') or '').lower()
    src_whatsapp = 1.0 if 'whatsapp' in src else 0.0
    src_import = 1.0 if ('excel' in src or 'import' in src) else 0.0
    src_ads = 1.0 if any(k in src for k in
                         ('meta', 'facebook', 'barq', 'ad')) else 0.0

    return [
        contact_count,
        days_since_created,
        inbound,
        outbound,
        project_present,
        phone_present,
        email_present,
        source_present,
        has_real_name,
        fresh_week,
        fresh_month,
        stale_60d,
        src_whatsapp,
        src_import,
        src_ads,
    ]

# ══════════════════════════════════════════════════════════════
#  ⚠️ الأرقام دي بتتقاس على إيه؟
# ══════════════════════════════════════════════════════════════
#
# `train()` كانت بتحسب الدقة على **نفس الصفوف اللي اتدرّبت
# عليها**. مفيش تقسيم، مفيش عيّنة محجوزة. يعني الرقم اللي
# بيظهر في الشاشة معناه «الموديل حفظ كام من اللي شافه» — مش
# «بيتوقّع صح كام في ليد جديد».
#
# ده مش تفصيلة أكاديمية: أي حد عايز يوصل الرقم ٩٠٪ يقدر يعمل
# كده في دقيقة (زوّد الخصائص أو الدورات) والموديل يبقى **أسوأ**
# على الليدز الحقيقية. الرقم اللي مايتقاسش على بيانات مخفية
# بيقيس الحفظ، والحفظ بيتحسّن لما التعميم بيسوء.
#
# دلوقتي بنقسم: ٧٥٪ تدريب، ٢٥٪ **محجوزة** الموديل عمره ما شافها،
# والرقم المعروض بيبقى بتاع المحجوزة. والاتنين بيترجّعوا عشان
# الفرق بينهم نفسه إشارة: فرق كبير = حفظ مش تعلّم.
def _evaluate(predict_fn, X, y):
    """دقة/إحكام/استدعاء/F1 لمجموعة معيّنة."""
    if not X:
        return {'accuracy': None, 'precision': None, 'recall': None,
                'f1_score': None, 'samples': 0}
    tp = fp = fn = tn = 0
    for xi, yi in zip(X, y, strict=False):
        pred = 1 if predict_fn(xi) >= 0.5 else 0
        if pred == 1 and yi == 1:
            tp += 1
        elif pred == 1 and yi == 0:
            fp += 1
        elif pred == 0 and yi == 1:
            fn += 1
        else:
            tn += 1
    n = len(X)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return {
        'accuracy': (tp + tn) / n,
        'precision': precision,
        'recall': recall,
        'f1_score': (2 * precision * recall / (precision + recall)
                     if (precision + recall) else 0.0),
        'samples': n,
        'true_positive': tp, 'false_positive': fp,
        'false_negative': fn, 'true_negative': tn,
    }


def _stratified_split(X, y, holdout=0.25, seed=17):
    """
    قسمة ثابتة ومتوازنة.

    **متوازنة** لأن الفئتين مش متساويتين (٨٨ متفاعل مقابل ١٣٩).
    قسمة عشوائية عادية ممكن تدي عيّنة محجوزة فيها ٣ إيجابيات بس،
    والاستدعاء وقتها بيبقى ضوضاء.

    و**ثابتة** (`seed`) عشان تدريبين على نفس البيانات يدّوا نفس
    الرقم — من غير كده كل ضغطة على «درّب» تدي رقم مختلف ومحدش
    يعرف إذا كان اتحسّن ولا الحظ لعب.
    """
    import random
    rnd = random.Random(seed)
    by_class = {0: [], 1: []}
    for i, yi in enumerate(y):
        by_class[1 if yi else 0].append(i)
    train_idx, test_idx = [], []
    for idxs in by_class.values():
        idxs = list(idxs)
        rnd.shuffle(idxs)
        cut = int(round(len(idxs) * holdout))
        # نضمن إن كل فئة ممثّلة في الاتنين طالما فيه صفين فأكتر
        if len(idxs) >= 2:
            cut = max(1, min(cut, len(idxs) - 1))
        test_idx.extend(idxs[:cut])
        train_idx.extend(idxs[cut:])
    rnd.shuffle(train_idx)
    rnd.shuffle(test_idx)
    return train_idx, test_idx


class LogisticRegressionClassifier:
    def __init__(self, weights: list = None, bias: float = 0.0):
        self.weights = weights if weights else [0.0] * len(FEATURE_KEYS)
        self.bias = bias

    def predict(self, features: list) -> float:
        """Predict probability of conversion (0.0 to 1.0)."""
        if len(features) != len(self.weights):
            # ⚠️ ٠.٥ هنا معناها «مش عارف» — والمشكلة إنها بتبان
            # زي أي تقييم تاني. بنسجّلها في اللوج عشان يبقى فيه
            # أثر، والمناداة اللي فوق بتفحص `is_stale` قبل ما
            # تستخدم الرقم أصلاً.
            logger.warning(
                'الموديل بيتنادى بـ%s خاصية وأوزانه %s — رجّعنا 0.5',
                len(features), len(self.weights))
            return 0.5
        z = sum(w * x for w, x in zip(self.weights, features, strict=False)) + self.bias
        return sigmoid(z)

    def train(self, X: list, y: list, epochs: int = 1000, lr: float = 0.01,
              holdout: float = 0.25) -> dict:
        """
        Train the model using Gradient Descent with Cross-Entropy Loss.
        X: list of lists (features)
        y: list of targets (0 or 1)
        """
        n_samples = len(X)
        if n_samples == 0:
            return {"error": "No training samples provided"}

        n_features = len(FEATURE_KEYS)
        self.weights = [0.0] * n_features
        self.bias = 0.0

        # ⚠️ التقسيم **الأول**، قبل أي حاجة تانية.
        #
        # المتوسط والانحراف بيتحسبوا من صفوف التدريب بس. لو
        # اتحسبوا من الكل، الموديل بيكون شاف شوية معلومات عن
        # العيّنة المحجوزة (توزيعها) — تسريب خفيف بيخلّي الرقم
        # متفائل شوية، وإحنا بنقيس عشان نعرف الحقيقة مش نتطمّن.
        tr_idx, te_idx = _stratified_split(X, y, holdout=holdout)
        if not te_idx:
            tr_idx, te_idx = list(range(n_samples)), []

        # Scaling: Z-score normalization — من شق التدريب بس
        means = [0.0] * n_features
        stds = [1.0] * n_features
        n_tr_rows = len(tr_idx) or 1
        for j in range(n_features):
            col = [X[i][j] for i in tr_idx]
            means[j] = sum(col) / n_tr_rows
            variance = sum((x - means[j])**2 for x in col) / n_tr_rows
            stds[j] = math.sqrt(variance) if variance > 1e-9 else 1.0

        # التطبيع بيتطبّق على الكل (بمعاملات التدريب) عشان نقدر
        # نقيس على المحجوزة بنفس المقياس اللي الموديل اتعلّم بيه.
        X_norm = []
        for i in range(n_samples):
            x_norm = [(X[i][j] - means[j]) / stds[j] for j in range(n_features)]
            X_norm.append(x_norm)

        # Gradient Descent Loop — على شق التدريب بس
        for _ in range(epochs):
            dw = [0.0] * n_features
            db = 0.0
            loss = 0.0

            for i in tr_idx:
                xi = X_norm[i]
                yi = y[i]

                # Predict
                z = sum(w * x for w, x in zip(self.weights, xi, strict=False)) + self.bias
                pi = sigmoid(z)

                # Error
                error = pi - yi

                # Gradients
                for j in range(n_features):
                    dw[j] += error * xi[j]
                db += error

                # Add log loss (with clipping to prevent log(0))
                p_clipped = max(1e-15, min(1.0 - 1e-15, pi))
                loss += - (yi * math.log(p_clipped) + (1 - yi) * math.log(1 - p_clipped))

            # Update weights and bias
            n_tr = len(tr_idx) or 1
            for j in range(n_features):
                self.weights[j] -= lr * (dw[j] / n_tr)
            self.bias -= lr * (db / n_tr)

        # ⚠️ القياس بقى على **العيّنة المحجوزة** — صفوف الموديل
        # عمره ما شافها. الرقم اللي فوق (`accuracy` وإخواته) هو
        # ده؛ وأرقام التدريب بترجّع جنبه باسم `train_*`.
        def _p(xi):
            z = sum(w * x for w, x in zip(self.weights, xi, strict=False)) + self.bias
            return sigmoid(z)

        train_m = _evaluate(_p, [X_norm[i] for i in tr_idx], [y[i] for i in tr_idx])
        val_m = _evaluate(_p, [X_norm[i] for i in te_idx], [y[i] for i in te_idx])

        # خط الأساس الغبي: توقّع الفئة الأكبر دايماً. أي موديل
        # تحته أسوأ من عدم وجوده — وده السياق اللي بيخلّي ٧٥٪
        # تبان كويسة أو وحشة.
        pos = sum(1 for v in y if v)
        baseline = max(pos, n_samples - pos) / n_samples if n_samples else None

        out = dict(val_m)
        out.update({
            "train_accuracy": train_m.get("accuracy"),
            "train_f1_score": train_m.get("f1_score"),
            "train_samples": train_m.get("samples"),
            "validation_samples": val_m.get("samples"),
            "baseline_accuracy": baseline,
            "metrics_measured_on": "holdout",
            "positives": pos,
            "negatives": n_samples - pos,
            "weights": self.weights,
            "bias": self.bias,
            "means": means,
            "stds": stds,
            "samples": n_samples,
            "trained_at": datetime.utcnow().isoformat(),
        })
        # فرق كبير بين التدريب والمحجوزة = حفظ مش تعلّم.
        try:
            gap = (train_m["accuracy"] or 0) - (val_m["accuracy"] or 0)
            out["overfit_gap"] = round(gap, 4)
        except Exception:
            out["overfit_gap"] = None
        return out

    def to_json(self, means: list, stds: list) -> dict:
        """Serialize weights and normalization parameters."""
        return {
            "weights": self.weights,
            "bias": self.bias,
            "means": means,
            "stds": stds,
            "feature_keys": FEATURE_KEYS
        }

    @classmethod
    def from_json(cls, data: dict):
        """
        بيرجّع الموديل من الصيغة المحفوظة.

        ⚠️ وبيعلّم عليه **قديم** لو الخصائص اتغيّرت من ساعة ما
        اتدرّب.

        من غير العلامة دي، الموديل القديم (٨ أوزان) بيتقابل مع
        خصائص جديدة (١٥) و`predict` بترجّع ٠.٥ **في صمت** — يعني
        كل ليد في النظام تقييمه ٥٠ بالظبط، والشاشة تقول «الموديل
        نشط ويعمل ✅» وهي بتدّي رقم ثابت لا معنى له.
        """
        if not data or "weights" not in data:
            model = cls()
            model.is_stale = True
            model.stale_reason = 'مفيش موديل مدرّب لسه'
            return model
        model = cls(weights=data["weights"], bias=data.get("bias", 0.0))
        saved_keys = data.get("feature_keys") or []
        model.is_stale = (len(data["weights"]) != len(FEATURE_KEYS)
                          or (saved_keys and list(saved_keys) != FEATURE_KEYS))
        model.stale_reason = (
            f'الموديل اتدرّب على {len(data["weights"])} خاصية '
            f'والنظام دلوقتي بيحسب {len(FEATURE_KEYS)} — محتاج تدريب'
            if model.is_stale else '')
        model.means = data.get("means", [0.0] * len(FEATURE_KEYS))
        model.stds = data.get("stds", [1.0] * len(FEATURE_KEYS))
        return model

    def predict_probability(self, features: list) -> float:
        """Predict conversion probability, applying scaling if means/stds exist."""
        means = getattr(self, "means", [0.0] * len(FEATURE_KEYS))
        stds = getattr(self, "stds", [1.0] * len(FEATURE_KEYS))

        # Normalize features
        norm_features = []
        for j in range(len(features)):
            val = (features[j] - means[j]) / stds[j] if j < len(stds) else features[j]
            norm_features.append(val)

        return self.predict(norm_features)
