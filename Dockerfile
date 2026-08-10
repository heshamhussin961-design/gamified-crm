# syntax=docker/dockerfile:1.7
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd -m -u 1000 app && chown -R app:app /app
USER app

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://localhost:5000/api/config || exit 1

# `%(D)s` = زمن الطلب بالمايكروثانية. من غيره اللوج بيقول إيه اللي
# اتنده ومابيقولش خد قد إيه — وده اللي خلّى تشخيص «التهنيجة» تخميناً.
# باقي الصيغة هي الافتراضية بحرفها عشان أي أداة بتقرا اللوج ماتتلخبطش.
#
# `--timeout 90`: الافتراضي ٣٠ ثانية. `/api/bot/followups/run` بياخد
#   ٤ ثواني في المتوسط، بس هو بيبعت واتساب في loop — أي بطء من ميتا
#   كان بيخلّي جونيكورن **يقتل الـworker** في نص الشغل، فالمتابعات
#   بتتبعت نصّين والليدز بتفضل بحالة نص محدّثة.
# `--max-requests 1000 --max-requests-jitter 100`: الـworker بيتجدّد
#   كل ~١٠٠٠ طلب. الكاشات في الذاكرة (توكن/دور/قفل/throttle) بتكبر
#   من غير حد أعلى حقيقي، والتجديد بينضّفها. الـjitter عشان الأربعة
#   مايتجدّدوش في نفس اللحظة ويسيبوا ثانية من غير أي worker.
CMD ["gunicorn", "-w", "4", "-k", "gthread", "--threads", "8", \
     "--timeout", "90", "--graceful-timeout", "30", \
     "--max-requests", "1000", "--max-requests-jitter", "100", \
     "-b", "0.0.0.0:5000", "--access-logfile", "-", "--error-logfile", "-", \
     "--access-logformat", "%(h)s %(l)s %(u)s %(t)s \"%(r)s\" %(s)s %(b)s \"%(f)s\" \"%(a)s\" %(D)sus", \
     "app:app"]
