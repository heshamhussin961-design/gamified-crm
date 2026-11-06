"""Resolve only server-receipted files belonging to the same workflow owner."""
import hashlib
from pathlib import Path
from urllib.parse import urlsplit,unquote
from company_workflows import WorkflowError


def resolve(actor, artifact, root=None):
    if root is None:
        from modules.company_chat import _AGENT_FILES
        root=Path(_AGENT_FILES)
    root=Path(root).resolve()/str(actor)
    path=urlsplit(str(artifact.get('url',''))).path
    prefix='/api/agent/persona-file/'+str(actor)+'/'
    if not path.startswith(prefix):
        raise WorkflowError('ملف التسليم غير تابع لصاحب التكليف',403)
    name=unquote(path[len(prefix):])
    if not name or '/' in name or '\\' in name or name in ('.','..'):
        raise WorkflowError('مسار ملف التسليم غير صالح')
    target=(root/name).resolve()
    if target.parent!=root or not target.is_file():
        raise WorkflowError('ملف التسليم غير موجود')
    if not 0<target.stat().st_size<=20_000_000:
        raise WorkflowError('حجم ملف التسليم غير مدعوم')
    raw=target.read_bytes()
    if len(raw)!=artifact.get('bytes') or hashlib.sha256(raw).hexdigest()!=artifact.get('sha256'):
        raise WorkflowError('محتوى ملف التسليم تغير؛ يلزم تسليم جديد قبل التنفيذ',409)
    return target
