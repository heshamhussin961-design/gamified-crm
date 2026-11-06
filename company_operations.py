"""This release authorizes internal workflow outputs, not external business mutations."""
from company_workflows import WorkflowError
CATALOG={}

def validate(kind,payload,agent):
    raise WorkflowError('العملية غير متاحة في هذا التثبيت؛ لم تنفذ',403)

def prompt_catalog():
    return 'No external operations are available. Return internal work and recorded artifacts only.'
