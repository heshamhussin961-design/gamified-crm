import json
import pytest
from company_workflow_runner import ticket_draft,file_delivery
from company_workflows import WorkflowError


def test_ticket_preserves_owner_subject_and_support_content():
    assert ticket_draft(json.dumps({'title':'قبول الرد خلال24ساعة','description':'الرد خلال24ساعة وليس الحل'}))==('قبول الرد خلال24ساعة','الرد خلال24ساعة وليس الحل')


@pytest.mark.parametrize('value',['not json',[],{}, {'title':'x','description':''},
    {'title':'x'*201,'description':'body'},{'title':'x','description':'body','status':'open'}])
def test_invalid_ticket_draft_does_not_claim_creation(value):
    with pytest.raises(WorkflowError):ticket_draft(value if isinstance(value,str) else json.dumps(value))


def test_file_confirmation_requires_real_artifact_and_retains_review_limit():
    with pytest.raises(WorkflowError):file_delivery([], 'unverified claimed link')
    result=file_delivery([{'name':'policy.txt','bytes':78,'sha256':'verified'}], '\nhttps://example.invalid/private-file')
    assert 'تم حفظ 1 ملف' in result and 'المحتوى والتنسيق يحتاجان المراجعة' in result
    assert 'https://example.invalid/private-file' in result
