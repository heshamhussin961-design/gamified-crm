from pathlib import Path
import pytest
from tools import extract_offplan_pdf as pdf


def test_native_text_and_page_order_survive_ocr(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['Price AED 1500','', 'Terms original'], 'fixture'))
    monkeypatch.setattr(pdf,'ocr_page',lambda file,page,cache:{'text':'Apartment 205','confidence':90})
    result=pdf.extract(Path('synthetic.pdf'),ocr=True)
    assert result['pages']==3 and result['ocr_pages']==[2] and not result['low_confidence_pages']
    assert result['text']=='\n\nPage 1\nPrice AED 1500\n\nPage 2\nApartment 205\n\nPage 3\nTerms original'


def test_uncertain_ocr_is_explicit_and_missing_engine_is_not_complete(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['', ''], 'fixture'))
    def ocr(file,page,cache):
        if page==2:raise RuntimeError('OCR unavailable')
        return {'text':'Uncertain text 1800','confidence':30}
    monkeypatch.setattr(pdf,'ocr_page',ocr)
    result=pdf.extract(Path('synthetic.pdf'),ocr=True)
    assert result['low_confidence_pages']==[1] and result['pages_without_text']==[2]


def test_no_ocr_option_never_runs_recognition(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['', 'English source'], 'fixture'))
    monkeypatch.setattr(pdf,'ocr_page',lambda *a:(_ for _ in ()).throw(AssertionError('OCR unexpectedly called')))
    assert pdf.extract(Path('synthetic.pdf'))['pages_without_text']==[1]


def test_native_numbers_are_retained_when_ocr_reads_a_different_digit(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['205 1,500'], 'fixture'))
    monkeypatch.setattr(pdf,'ocr_page',lambda *a:{'text':'Apartment 208 Price 1,500','confidence':95})
    result=pdf.extract(Path('synthetic.pdf'),ocr=True)
    assert '205 1,500' in result['text'] and 'Apartment 208' in result['text']
    assert result['numeric_conflict_pages']==[1]


def test_tsv_reconstructs_lines_without_inventing_numeric_tokens():
    raw='block_num\tpar_num\tline_num\tconf\ttext\n1\t1\t1\t92\tAED\n1\t1\t1\t85\t1,500\n1\t1\t2\t90\tFloor\n1\t1\t2\t90\t18\n'
    text,confidence=pdf.tsv_text(raw)
    assert text=='AED 1,500\nFloor 18' and 85<confidence<95


def test_document_translation_reuses_labels_but_preserves_every_line_and_number():
    from offplan_documents import document_words,assemble_document
    from offplan_translation import digest
    original='Page 1\nPrice    AED 1,500\nLiving room\n\nPage 2\nPrice AED 1,500\nLiving room\n205\n'
    wanted=document_words(original)
    assert set(wanted.values())=={'Price AED 1,500','Living room'}
    arabic=assemble_document(original,{digest('Price AED 1,500'):'السعر 1,500 درهم',digest('Living room'):'غرفة المعيشة'})
    assert arabic=='صفحة 1\nالسعر 1,500 درهم\nغرفة المعيشة\n\nصفحة 2\nالسعر 1,500 درهم\nغرفة المعيشة\n205\n'


def test_unmapped_font_codes_require_ocr_and_are_not_property_numbers(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['/gid00021/gid00035/gid00045\n1,500'], 'fixture'))
    assert pdf.extract(Path('synthetic.pdf'))['pages_without_text']==[1]
    monkeypatch.setattr(pdf,'ocr_page',lambda *a:{'text':'Price AED 1,500','confidence':92})
    result=pdf.extract(Path('synthetic.pdf'),ocr=True)
    assert result['ocr_pages']==[1] and result['unmapped_glyph_pages']==[1]
    assert not result['numeric_conflict_pages'] and '/gid' not in result['text']


def test_empty_ocr_cannot_mark_broken_font_page_complete(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['(cid:21)(cid:35)(cid:45)'], 'fixture'))
    monkeypatch.setattr(pdf,'ocr_page',lambda *a:{'text':'','confidence':None})
    assert pdf.extract(Path('synthetic.pdf'),ocr=True)['pages_without_text']==[1]


def test_one_unmapped_glyph_or_encoded_space_requires_recognition(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:(['Room (cid:123)', 'One\x03Bedroom\x12\x14', '\x07 Living room\nBedroom'], 'fixture'))
    result=pdf.extract(Path('synthetic.pdf'))
    assert result['pages_without_text']==[1,2]
    assert result['unmapped_glyph_pages']==[1,2]
    assert pdf.extraction_state(result)=='needs_ocr'


def test_empty_ocr_on_scanned_floorplan_is_not_certified_photo_only(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:([''], 'fixture'))
    monkeypatch.setattr(pdf,'ocr_page',lambda *a:{'text':'','confidence':None})
    result=pdf.extract(Path('synthetic.pdf'),ocr=True)
    assert result['unreviewed_empty_pages']==[1]
    assert pdf.extraction_state(result)=='needs_ocr'


def test_high_average_confidence_does_not_verify_floorplan_numbers(monkeypatch):
    monkeypatch.setattr(pdf,'native_pages',lambda file:([''], 'fixture'))
    monkeypatch.setattr(pdf,'ocr_page',lambda *a:{'text':'Sizes 973.57 - 85713','confidence':97})
    result=pdf.extract(Path('synthetic.pdf'),ocr=True)
    assert not result['low_confidence_pages']
    assert result['unverified_ocr_pages']==[1]
    assert pdf.extraction_state(result)=='extraction_review'


@pytest.mark.parametrize('glyph',['\ue038','\uf8ff','\U000f0000','\U000ffffd','\U00100000','\U0010fffd','\ufffd'])
def test_private_font_glyph_inside_readable_prose_cannot_be_called_complete(monkeypatch,glyph):
    source='Contemp'+glyph+'rary luxury\nPrice AED 1,500'
    monkeypatch.setattr(pdf,'native_pages',lambda file:([source,'غرفة نوم 205'], 'fixture'))
    result=pdf.extract(Path('synthetic.pdf'))
    assert result['pages_without_text']==[1]
    assert result['unmapped_glyph_pages']==[1]
    assert source in result['text']
    assert pdf.extraction_state(result)=='needs_ocr'


def test_actual_arabic_ligatures_and_layout_marks_remain_valid_native_text(monkeypatch):
    source='\u202bغرفة نوم 205\u202c\n\ufefb\n\x07 Living room\n\ufb01nishes'
    monkeypatch.setattr(pdf,'native_pages',lambda file:([source], 'fixture'))
    result=pdf.extract(Path('synthetic.pdf'))
    assert not result['pages_without_text']
    assert pdf.extraction_state(result)=='extracted'
