"""Bounded, explicitly selected OpenAI generation with verified final dimensions."""
import base64
import hashlib
import io
import re
from pathlib import Path
from urllib.parse import urlsplit,unquote
from decimal import Decimal
from datetime import datetime
from PIL import Image
from company_workflows import WorkflowError

RESERVATION=Decimal('.30')


def saved_image_bytes(actor,url,width,height):
    """Receipt the optimized file actually served, never the pre-save encoding."""
    from modules.company_chat import _AGENT_FILES
    root=(Path(_AGENT_FILES)/str(actor)).resolve()
    path=unquote(urlsplit(url).path)
    prefix='/api/agent/persona-file/'+str(actor)+'/'
    if not path.startswith(prefix):raise WorkflowError('مسار الصورة المحفوظة غير صالح',409)
    name=path[len(prefix):]
    if not name or '/' in name or '\\' in name:raise WorkflowError('مسار الصورة المحفوظة غير صالح',409)
    file=(root/name).resolve()
    if file.parent!=root or not file.is_file() or not 0<file.stat().st_size<=20_000_000:
        raise WorkflowError('ملف الصورة المحفوظة غير متاح',409)
    content=file.read_bytes()
    with Image.open(io.BytesIO(content)) as image:
        image.load()
        if image.format!='PNG' or image.size!=(width,height):raise WorkflowError('مقاس الصورة المحفوظة غير مطابق',409)
    return content


def reserve_image_slot():
    import core
    from modules.company_chat import _IMG_DAILY_MAX
    day='img_count_'+datetime.utcnow().strftime('%Y%m%d')
    def reserve(old):
        count=int(old or 0)
        if count>=_IMG_DAILY_MAX:raise WorkflowError('وصلنا حد الصور اليوم؛ لم يبدأ توليد جديد',409)
        return count+1
    core.update_setting(day,reserve,default=0)


def dimensions(text):
    match=re.search(r'(?<!\d)(\d{3,4})\s*[x×*]\s*(\d{3,4})(?!\d)',text)
    if match:
        width,height=map(int,match.groups())
        if not min(width,height) >= 512 or max(width,height)>2048 or max(width,height)>min(width,height)*3:
            raise WorkflowError('أبعاد الصورة خارج المقاسات المتاحة لهذا التكليف')
    elif re.search(r'ستوري|story|reel|ريل',text,re.I):width,height=1080,1920
    elif re.search(r'كاروسيل|carousel',text,re.I):width,height=1080,1350
    else:width,height=1080,1080
    # The generation endpoint requires multiples of 16. Final delivery is resized
    # to the owner's exact size, with the verified dimensions in the receipt.
    if (width,height)==(1080,1920):size='1152x2048'
    elif (width,height)==(1080,1350):size='1024x1280'
    else:
        w=((width+15)//16)*16;h=((height+15)//16)*16
        if w*h<655360:raise WorkflowError('الصورة أصغر من الحد المتاح للتوليد')
        size=f'{w}x{h}'
    return width,height,size


def generate(instruction,prompt,actor,remaining,choice,role,on_usage=None,source=None):
    if role not in ('owner','admin'):raise WorkflowError('توليد صورة جديدة يحتاج المالك أو الأدمن',403)
    if choice!='new':raise WorkflowError('اختار صورة جديدة عند إنشاء التكليف أو استخدم بنك الصور من شات دارين؛ لم يبدأ توليد مدفوع',409)
    if remaining is not None and Decimal(str(remaining))<RESERVATION:raise WorkflowError('المتبقي للتكليف لا يكفي لحجز تكلفة الصورة',409)
    from modules.company_chat import _file_key,_png_link
    from openai_company_agents import client,_reserve,_refund,mark_uncertain_image,last_run_meta
    if not _file_key():raise WorkflowError('توقيع تسليم الصور غير مهيأ',503)
    width,height,size=dimensions(instruction)
    original=None
    if source:
        mime=source.get('mime_type')
        try:
            if mime not in ('image/png','image/jpeg','image/webp') or len(source.get('file',''))>14000000:raise ValueError()
            raw=base64.b64decode(source['file'],validate=True)
            if not raw or len(raw)>10000000:raise ValueError()
            with Image.open(io.BytesIO(raw)) as uploaded:uploaded.verify()
            original=('original.'+mime.split('/')[1],io.BytesIO(raw),mime)
        except (ValueError,TypeError,KeyError,OSError):raise WorkflowError('الصورة المرفقة غير صالحة؛ لم يبدأ تعديل مدفوع') from None
    api=client(180)
    _reserve(RESERVATION)
    try:
        reserve_image_slot()
    except Exception:
        _refund(RESERVATION)
        raise
    mark_uncertain_image(RESERVATION)
    # No retry, including after timeout. The caller marks an unknown paid result
    # for review rather than silently issuing a second generation request.
    # The workflow request may contain other departments' tasks. Only the
    # designer's reviewed visual brief belongs in the artwork prompt.
    params={'model':'gpt-image-2','prompt':('Create the artwork described below. Final delivery '+str(width)+'x'+str(height)+'.\n'+prompt)[:6000],
      'size':size,'quality':'medium','output_format':'png','n':1}
    response=api.images.edit(image=original,**params) if original else api.images.generate(**params)
    value=response.model_dump();usage=value.get('usage') or {}
    cost=(Decimal(str(usage.get('input_tokens') or 0))*Decimal('.000008')
          +Decimal(str(usage.get('output_tokens') or 0))*Decimal('.000030'))
    if not usage:cost=RESERVATION
    if cost<=RESERVATION:_refund(RESERVATION-cost)
    else:
        import company_agent_runtime
        company_agent_runtime._add_spend(float(cost-RESERVATION))
    import company_agent_runtime
    company_agent_runtime.add_usage('OpenAI صور',float(cost),images=1,model='gpt-image-2')
    if on_usage:on_usage(cost)
    last_run_meta()
    data=(value.get('data') or [{}])[0].get('b64_json')
    if not data:raise WorkflowError('لم يرجع مولد الصور صورة قابلة للتسليم',409)
    raw=base64.b64decode(data,validate=True)
    if len(raw)>20_000_000:raise WorkflowError('حجم الصورة أكبر من حد التسليم',409)
    with Image.open(io.BytesIO(raw)) as image:
        image.load()
        image=image.resize((width,height),Image.Resampling.LANCZOS)
        output=io.BytesIO();image.save(output,format='PNG');content=output.getvalue()
    note,url=_png_link('data:image/png;base64,'+base64.b64encode(content).decode(),actor)
    if not url:raise WorkflowError('فشل حفظ وتسليم الصورة؛ لا تعاد الدعوة المدفوعة تلقائيا',409)
    content=saved_image_bytes(actor,url,width,height)
    return {'name':'design.png','url':url,'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest(),
      'width':width,'height':height,'text':'OpenAI-generated image; exact delivered dimensions '+str(width)+'x'+str(height)},cost,note
