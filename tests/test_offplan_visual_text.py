import json,struct
from types import SimpleNamespace
import pytest
import offplan_visual_text as visual


def png(width=1400,height=990):
 return b'\x89PNG\r\n\x1a\n'+b'\0'*8+struct.pack('>II',width,height)+b'fixture'


def test_visual_image_bounds_and_result_shape():
 assert len(visual.image_identity(png()))==64
 for bad in (b'not an image',png(9999,1400),png(0,1)):
  with pytest.raises(ValueError):visual.image_identity(bad)
 for bad in ('{"text":2,"unreadable":[]}','{"text":"room","unreadable":"unknown"}'):
  with pytest.raises(ValueError):visual.decode(bad)
 assert visual.decode('{"text":"","unreadable":[]}')=={'text':'','unreadable':[]}


def test_cached_visual_page_never_calls_provider_and_tenant_is_fenced(monkeypatch):
 import core,openai_company_agents
 monkeypatch.setattr(core,'get_tenant',lambda:'owner-org')
 monkeypatch.setattr(visual,'claim',lambda *a:{'text':'Living room','unreadable':[]})
 monkeypatch.setattr(openai_company_agents,'client',lambda *a:pytest.fail('Cached receipt made a paid call'))
 result=visual.transcribe_page('owner-org',png(),'a'*64,1)
 assert result['cached'] and result['cost_usd']==0
 with pytest.raises(PermissionError):visual.transcribe_page('other-org',png(),'a'*64,1)


def test_original_numbers_labels_and_unreadable_fragments_remain_exact():
 value={'text':'Sizes: 973.57 - 857.13 SQ.FT.\nKITCHEN\nKITCHEN','unreadable':['lower right label']}
 assert visual.decode(json.dumps(value))==value


def test_arabic_presence_does_not_accept_fragmented_or_truncated_prose():
 from offplan_translation import restore
 for text in ('المطابخ مجهزة بأجهزة ميiele','بيلavista مشروع سكني','ويbridge غاردنز'):
  with pytest.raises(ValueError,match='mixed-script'):restore(text,[])
 with pytest.raises(ValueError,match='coverage'):restore('هذا وصف ناقص.',[],original='Full original paragraph about the project. '*20)
 with pytest.raises(ValueError,match='English'):restore('من المجتمعات السكنية suburban',[])
 assert restore('تقنية LED والمساحة ⟦N0⟧ متر مربع',['125.50'])=='تقنية LED والمساحة 125.50 متر مربع'
