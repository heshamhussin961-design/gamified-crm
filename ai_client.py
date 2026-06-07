"""
🤖 AI Client — يدعم Gemini (مجاني) أو Claude (Anthropic) أو OpenAI.
Priority: GEMINI_API_KEY > ANTHROPIC_API_KEY > OPENAI_API_KEY.
Returns structured lead advice: suggestion, lead_score, sentiment, recommended_action.
"""

import json
import logging
import os
import re

logger = logging.getLogger(__name__)

# Read DISABLE_GEMINI from env (defaults to True = disabled)
_DISABLE_GEMINI = os.getenv('DISABLE_GEMINI', 'true').strip().lower() in ('true', '1', 'yes')


def _get_key(name: str) -> str:
    """Lazy getter so keys resolve after load_dotenv()."""
    return os.getenv(name, '') or ''


def _gemini_key() -> str:
    return '' if _DISABLE_GEMINI else _get_key('GEMINI_API_KEY')


def _anthropic_key() -> str:
    return _get_key('ANTHROPIC_API_KEY')


def _openai_key() -> str:
    return _get_key('OPENAI_API_KEY')


def _ai_model() -> str:
    return _get_key('AI_MODEL')

SYSTEM_PROMPT = """أنت مساعد مبيعات عربي خبير. هدفك مساعدة الموظف في إقناع العميل وإغلاق الصفقة.
ردودك دايماً بالعربية، مختصرة (جملتين بحد أقصى للاقتراح)، وعملية.
دايماً رد بـ JSON فقط بالشكل ده:
{
  "suggestion": "نص الاقتراح للموظف — مش رسالة للعميل",
  "lead_score": رقم من 0 لـ 100,
  "sentiment": "positive | neutral | negative",
  "recommended_action": "call | whatsapp | meeting | follow_up | close_deal | drop",
  "recommended_template": "اسم قالب مناسب أو null"
}"""


def _build_user_prompt(lead: dict, messages: list) -> str:
    msgs_text = '\n'.join(
        f"- {'العميل' if m.get('direction') == 'inbound' else 'الموظف'}: {m.get('message_text', '')}"
        for m in (messages or [])[:15]
    ) or '(لا توجد محادثات بعد)'

    sig = _extract_signals(lead, messages)
    engagement = (
        f"- عدد رسائل العميل: {sig['inbound_count']} / رسائل الموظف: {sig['outbound_count']}\n"
        f"- آخر رسالة من العميل من: {sig['hours_since_inbound_txt']}\n"
        f"- إشارات نية الشراء في كلامه: {sig['intent_hits_txt']}"
    )

    return f"""بيانات الليد:
- الاسم: {lead.get('name') or 'غير معروف'}
- الموبايل: {lead.get('phone')}
- الحالة الحالية: {lead.get('status')}
- الجودة: {lead.get('quality')}
- عدد مرات التواصل: {lead.get('contact_count') or 0}
- الحملة: {(lead.get('projects') or {}).get('name') or 'غير محدد'}

مؤشرات التفاعل:
{engagement}

آخر المحادثات:
{msgs_text}

حلّل الموقف وارجع الـ JSON."""


def _parse_response(text: str) -> dict:
    """استخرج JSON من رد الـ LLM (حتى لو في نص زيادة)."""
    text = (text or '').strip()
    m = re.search(r'\{.*\}', text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return {
        'suggestion': text[:300] or 'تعذر تحليل الرد من الـ AI',
        'lead_score': 50,
        'sentiment': 'neutral',
        'recommended_action': 'follow_up',
        'recommended_template': None,
    }


def _call_gemini(lead: dict, messages: list) -> dict:
    import urllib.request
    model_name = _ai_model()
    model = model_name if (model_name and 'gemini' in model_name.lower()) else 'gemini-2.0-flash'
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={_gemini_key()}'
    payload = json.dumps({
        'contents': [{'parts': [{'text': SYSTEM_PROMPT + '\n\n' + _build_user_prompt(lead, messages)}]}],
        'generationConfig': {'maxOutputTokens': 400, 'temperature': 0.3},
    }).encode()
    req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read())
    text = data['candidates'][0]['content']['parts'][0]['text']
    parsed = _parse_response(text)
    parsed['_model'] = model
    parsed['_provider'] = 'gemini'
    return parsed


def _call_anthropic(lead: dict, messages: list) -> dict:
    import anthropic  # lazy import
    client = anthropic.Anthropic(api_key=_anthropic_key())
    model_name = _ai_model()
    model = model_name if (model_name and 'claude' in model_name.lower()) else 'claude-3-5-haiku-20241022'

    resp = client.messages.create(
        model=model,
        max_tokens=400,
        system=[{
            'type': 'text',
            'text': SYSTEM_PROMPT,
            'cache_control': {'type': 'ephemeral'},  # prompt caching
        }],
        messages=[{
            'role': 'user',
            'content': _build_user_prompt(lead, messages),
        }],
    )
    text = ''.join(block.text for block in resp.content if block.type == 'text')
    parsed = _parse_response(text)
    parsed['_model']  = model
    parsed['_cached'] = getattr(resp.usage, 'cache_read_input_tokens', 0) or 0
    return parsed


def _call_openai(lead: dict, messages: list) -> dict:
    import openai  # lazy import
    client = openai.OpenAI(api_key=_openai_key())
    model_name = _ai_model()
    model = model_name if (model_name and ('gpt' in model_name.lower() or 'o1' in model_name.lower() or 'o3' in model_name.lower())) else 'gpt-4o-mini'

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user',   'content': _build_user_prompt(lead, messages)},
        ],
        response_format={'type': 'json_object'},
        max_tokens=400,
    )
    text = resp.choices[0].message.content or ''
    parsed = _parse_response(text)
    parsed['_model'] = model
    return parsed


# Buying-intent keywords (Arabic + common franco/English) used to boost the score.
_INTENT_KEYWORDS = (
    'سعر', 'بكام', 'كام', 'تقسيط', 'مقدم', 'كاش', 'عايز اشتري', 'عاوز اشتري',
    'حجز', 'معاينة', 'ميعاد', 'متاح', 'موجود', 'تفاصيل', 'عرض', 'خصم',
    'price', 'installment', 'booking', 'available', 'visit', 'meeting', 'buy',
)


def _extract_signals(lead: dict, messages: list) -> dict:
    """Derive engagement features from a lead + its message history.

    Shared by the heuristic scorer, the LLM prompt, and the ML feature builder
    so all three see the same view of the lead.
    """
    import datetime
    msgs = messages or []
    inbound = [m for m in msgs if m.get('direction') == 'inbound']
    outbound = [m for m in msgs if m.get('direction') != 'inbound']

    # hours since the most recent inbound (client) message, if timestamped
    hours_since_inbound = None
    for m in reversed(inbound):
        ts = m.get('created_at') or m.get('timestamp')
        if not ts:
            continue
        try:
            if isinstance(ts, (int, float)):
                dt = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc)
            else:
                dt = datetime.datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
            now = datetime.datetime.now(datetime.timezone.utc)
            hours_since_inbound = max(0.0, (now - dt).total_seconds() / 3600.0)
        except Exception:
            pass
        break

    # buying-intent keyword hits across client messages
    blob = ' '.join((m.get('message_text') or m.get('body') or '') for m in inbound).lower()
    intent_hits = sum(1 for kw in _INTENT_KEYWORDS if kw in blob)

    if hours_since_inbound is None:
        hours_txt = 'غير معروف'
    elif hours_since_inbound < 24:
        hours_txt = f'{hours_since_inbound:.0f} ساعة (حديث)'
    else:
        hours_txt = f'{hours_since_inbound / 24:.0f} يوم'

    return {
        'inbound_count': len(inbound),
        'outbound_count': len(outbound),
        'has_inbound': bool(inbound),
        'hours_since_inbound': hours_since_inbound,
        'hours_since_inbound_txt': hours_txt,
        'intent_hits': intent_hits,
        'intent_hits_txt': (f'{intent_hits} إشارة' if intent_hits else 'لا يوجد'),
    }


def _fallback(lead: dict, messages: list = None) -> dict:
    """Smart heuristic fallback — no API keys needed."""
    status = lead.get('status', 'new')
    contacts = lead.get('contact_count') or 0
    msgs = messages or []
    sig = _extract_signals(lead, msgs)
    has_inbound = sig['has_inbound']

    suggestions = {
        'new': ('ابعت رسالة تعارف ودية واعرض مساعدتك. ابدأ بالاسم وذكر الحملة.', 'whatsapp'),
        'contacted': ('اسأل عن ميزانيته وموعد الشراء المتوقع. حاول تعرف احتياجاته الأساسية.', 'whatsapp'),
        'interested': ('ادعه لمكالمة قصيرة عشان تقرب منه الصفقة. جهز 2-3 خيارات مناسبة.', 'call'),
        'meeting_set': ('جهز عرض مخصص وأكد الميعاد قبلها بيوم. جهز إجابات للاعتراضات المتوقعة.', 'follow_up'),
        'negotiation': ('قدم عرض نهائي واضح بمميزات حصرية. لا تضغط أكتر من اللازم.', 'meeting'),
        'closed_won': ('مبروك! تابع مع العميل لضمان رضاه واطلب referral.', 'follow_up'),
        'closed_lost': ('اسأل عن سبب الرفض بلباقة. ممكن يفيدك في الصفقات الجاية.', 'follow_up'),
    }

    suggestion, action = suggestions.get(status, ('تابع معاه بعد يومين بدون ضغط.', 'follow_up'))

    # Smart scoring — status base + engagement signals
    score = 30
    score += {'new': 0, 'contacted': 10, 'interested': 25, 'meeting_set': 40, 'negotiation': 55, 'closed_won': 95, 'closed_lost': 5}.get(status, 0)
    if has_inbound:
        score += 12
    # active two-way conversation is a strong signal
    if sig['inbound_count'] >= 3:
        score += 8
    if contacts >= 3:
        score += 6
    # buying-intent keywords in the client's own words
    score += min(15, sig['intent_hits'] * 5)
    # recency: a fresh reply is hot; a cold lead decays
    h = sig['hours_since_inbound']
    if h is not None:
        if h < 24:
            score += 10
        elif h > 24 * 14:
            score -= 12
        elif h > 24 * 5:
            score -= 6
    score = max(0, min(100, score))

    sentiment = 'positive' if has_inbound or status in ('interested', 'meeting_set', 'negotiation') else 'neutral'
    if status == 'closed_lost':
        sentiment = 'negative'

    return {
        'suggestion': suggestion,
        'lead_score': score,
        'sentiment': sentiment,
        'recommended_action': action,
        'recommended_template': None,
        '_fallback': True,
    }


def analyze_lead(lead: dict, messages: list) -> dict:
    """
    Entry point. Picks the best available provider or returns a heuristic fallback.
    """
    if _gemini_key():
        try:
            return _call_gemini(lead, messages)
        except Exception as e:
            logger.error("Gemini lead analysis failed: %s", e, exc_info=True)
    if _anthropic_key():
        try:
            return _call_anthropic(lead, messages)
        except Exception as e:
            logger.error("Anthropic lead analysis failed: %s", e, exc_info=True)
    if _openai_key():
        try:
            return _call_openai(lead, messages)
        except Exception as e:
            logger.error("OpenAI lead analysis failed: %s", e, exc_info=True)
    return _fallback(lead, messages)


def read_cv_image(image_bytes: bytes, mime_type: str = 'image/jpeg') -> str:
    """استخراج بيانات الـ CV من صورة أو PDF باستخدام Gemini Vision أو OpenAI.

    Returns plain Arabic text summary (empty string on failure / no key).
    Supported mime types: image/jpeg, image/png, application/pdf.
    """
    if not image_bytes:
        return ''
    prompt = (
        'استخرج من صورة/ملف الـ CV ده: الاسم الكامل، سنوات الخبرة، '
        'المجال أو الوظيفة، أهم المهارات، ووسيلة التواصل. '
        'لخّصهم في نص عربي مختصر وواضح. لو مش CV، رد بكلمة: غير_صالح.'
    )

    # If it is a PDF, extract text directly using pypdf
    if 'pdf' in mime_type.lower():
        try:
            import io

            import pypdf
            pdf_file = io.BytesIO(image_bytes)
            reader = pypdf.PdfReader(pdf_file)
            extracted_text = ""
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    extracted_text += text + "\n"

            extracted_text = extracted_text.strip()
            if len(extracted_text) > 50:
                analysis_prompt = (
                    f"{prompt}\n\n"
                    f"محتوى ملف الـ PDF:\n"
                    f"{extracted_text[:4000]}"
                )
                return generate_text(analysis_prompt, max_tokens=600)
        except Exception as e:
            logger.error("PDF text extraction or analysis failed: %s", e, exc_info=True)

    if _gemini_key():
        try:
            import base64
            import urllib.request
            model = _ai_model() or 'gemini-2.0-flash'
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={_gemini_key()}'
            b64 = base64.b64encode(image_bytes).decode()
            payload = json.dumps({
                'contents': [{'parts': [
                    {'text': prompt},
                    {'inline_data': {'mime_type': mime_type, 'data': b64}},
                ]}],
                'generationConfig': {'maxOutputTokens': 600, 'temperature': 0.2},
            }).encode()
            req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            return data['candidates'][0]['content']['parts'][0]['text'].strip()
        except Exception:
            pass

    if _openai_key():
        try:
            if 'pdf' not in mime_type.lower():
                import base64

                import openai
                client = openai.OpenAI(api_key=_openai_key())
                b64 = base64.b64encode(image_bytes).decode()

                resp = client.chat.completions.create(
                    model='gpt-4o-mini',
                    messages=[
                        {
                            'role': 'user',
                            'content': [
                                {'type': 'text', 'text': prompt},
                                {
                                    'type': 'image_url',
                                    'image_url': {
                                        'url': f"data:{mime_type};base64,{b64}"
                                    }
                                }
                            ]
                        }
                    ],
                    max_tokens=600,
                    temperature=0.2
                )
                return (resp.choices[0].message.content or '').strip()
        except Exception as e:
            logger.error("OpenAI CV vision analysis failed: %s", e, exc_info=True)

    return ''


def transcribe_audio(audio_bytes: bytes, mime_type: str = 'audio/ogg') -> str:
    """تفريغ رسالة صوتية لنص عربي عبر Gemini أو OpenAI. Returns '' on failure/no key."""
    if not audio_bytes:
        return ''
    if _gemini_key():
        try:
            import base64
            import urllib.request
            model = _ai_model() or 'gemini-2.0-flash'
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={_gemini_key()}'
            b64 = base64.b64encode(audio_bytes).decode()
            payload = json.dumps({
                'contents': [{'parts': [
                    {'text': 'فرّغ الرسالة الصوتية دي لنص عربي بالظبط، من غير أي إضافات.'},
                    {'inline_data': {'mime_type': mime_type, 'data': b64}},
                ]}],
                'generationConfig': {'maxOutputTokens': 500, 'temperature': 0.1},
            }).encode()
            req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            return data['candidates'][0]['content']['parts'][0]['text'].strip()
        except Exception:
            pass

    if _openai_key():
        try:
            import io

            import openai
            client = openai.OpenAI(api_key=_openai_key())

            # Map mime type to file extension for OpenAI Whisper
            ext = 'ogg'
            if 'mp3' in mime_type.lower():
                ext = 'mp3'
            elif 'wav' in mime_type.lower():
                ext = 'wav'
            elif 'm4a' in mime_type.lower():
                ext = 'm4a'
            elif 'webm' in mime_type.lower():
                ext = 'webm'

            audio_file = io.BytesIO(audio_bytes)
            audio_file.name = f"audio.{ext}"

            resp = client.audio.transcriptions.create(
                model="whisper-1",
                file=audio_file,
                language="ar"
            )
            return (resp.text or '').strip()
        except Exception as e:
            logger.error("OpenAI transcription failed: %s", e, exc_info=True)

    return ''


def analyze_chat(name: str, phone: str, messages: list) -> dict:
    """تحليل محادثة واتساب خام → {summary, score, status}.

    يعيد استخدام analyze_lead (اللي عنده fallback ذكي بدون مفاتيح).
    messages: [{direction: 'inbound'|'outbound', body: '...'}]
    """
    lead = {
        'name': name, 'phone': phone, 'status': 'new', 'quality': 'cold',
        'contact_count': len(messages or []),
    }
    mapped = [
        {'direction': m.get('direction', 'inbound'),
         'message_text': m.get('body') or m.get('message_text', '')}
        for m in (messages or [])
    ]
    res = analyze_lead(lead, mapped)
    return {
        'summary': res.get('suggestion', ''),
        'score': res.get('lead_score', 50),
        'status': res.get('recommended_action', 'follow_up'),
    }


def generate_text(prompt: str, max_tokens: int = 600) -> str:
    """
    Free-form text generation (not lead-specific).
    Used for weekly reports, summaries, etc.
    Returns plain text string.
    """
    if _gemini_key():
        try:
            import urllib.request
            model_name = _ai_model()
            model = model_name if (model_name and 'gemini' in model_name.lower()) else 'gemini-2.0-flash'
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={_gemini_key()}'
            payload = json.dumps({
                'contents': [{'parts': [{'text': prompt}]}],
                'generationConfig': {'maxOutputTokens': max_tokens, 'temperature': 0.3},
            }).encode()
            req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read())
            return data['candidates'][0]['content']['parts'][0]['text'].strip()
        except Exception as e:
            logger.error("Gemini text generation failed: %s", e, exc_info=True)
    if _anthropic_key():
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=_anthropic_key())
            model_name = _ai_model()
            model = model_name if (model_name and 'claude' in model_name.lower()) else 'claude-3-5-haiku-20241022'
            resp = client.messages.create(
                model=model,
                max_tokens=max_tokens,
                messages=[{'role': 'user', 'content': prompt}],
            )
            return ''.join(b.text for b in resp.content if b.type == 'text').strip()
        except Exception as e:
            logger.error("Anthropic text generation failed: %s", e, exc_info=True)
    if _openai_key():
        try:
            import openai
            client = openai.OpenAI(api_key=_openai_key())
            model_name = _ai_model()
            model = model_name if (model_name and ('gpt' in model_name.lower() or 'o1' in model_name.lower() or 'o3' in model_name.lower())) else 'gpt-4o-mini'
            resp = client.chat.completions.create(
                model=model,
                messages=[{'role': 'user', 'content': prompt}],
                max_tokens=max_tokens,
            )
            return (resp.choices[0].message.content or '').strip()
        except Exception as e:
            logger.error("OpenAI text generation failed: %s", e, exc_info=True)
    return ''  # caller handles empty string
