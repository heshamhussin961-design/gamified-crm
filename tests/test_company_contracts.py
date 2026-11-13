import io
import pytest
from pypdf import PdfReader
import company_contracts as contracts


def test_contract_uses_exact_commission_basis_and_no_licence_field():
    texts = contracts.clauses('AL SAEB', 'Synthetic Person', 'part_time')
    joined = '\n'.join(texts['en'])
    assert '50%' in joined and 'BEFORE any expense deduction' in joined
    assert 'No fixed salary' in joined
    assert 'licence number' not in joined.lower()
    assert 'رقم الرخصة' not in str(texts)
    assert 'UNSIGNED DRAFT' in joined and 'work permit' in joined
    assert 'Synthetic Person' in joined


@pytest.mark.parametrize('text', ['اعملي عقود للناس الموجودة', 'اعمل عقد فريلانس للموظفين', 'Create part-time contracts for staff'])
def test_explicit_contract_request_opens_an_action(text):
    assert contracts.intent(text)


@pytest.mark.parametrize('text', ['لا تعمل عقود للموظفين', 'اشرح معنى عقد العمل', 'Do not create employee contracts', 'عقود المشاريع موجودة فين'])
def test_not_a_contract_creation_request(text):
    assert not contracts.intent(text)


def test_real_pdf_contains_staff_name_and_terms_on_two_pages():
    data = contracts.render_pdf('AL SAEB', 'Synthetic Person', 'freelance')
    pdf = PdfReader(io.BytesIO(data))
    assert len(pdf.pages) == 2
    english = pdf.pages[1].extract_text()
    assert 'Synthetic Person' in english and 'BEFORE any expense deduction' in english
    assert 'UNSIGNED DRAFT' in english and '50%' in english
