from pathlib import Path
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
