"""
تغذيات البوابات (`generate_pf_xml`) — تهريب قيم الـXML.

⚠️ عيبين:

١. حقول كتير كانت بتتشابك **خام**: `reference_number` و
   `permit_number` (الموظف بيكتبهم بإيده) والسعر والمساحة وإيميل
   وتليفون المندوب. قيمة فيها `</permit_number>` بتكسر المستند كله.

   الأثر أكبر من صف واحد: التغذية دي بتروح لبروبرتي فايندر وبيوت،
   وXML مكسور معناه **كل** المخزون بيترفض عندهم مش العقار ده بس.

٢. `cdata()` كانت بتشيل `]]>` مرة واحدة. النص `]]]]>>` بعد
   الاستبدال بيبقى `]]>` — الاستبدال نفسه بيرجّع المُنهي للحياة،
   والوصف بيخرج من الـCDATA.

الاختبارات بتتحقق بتحليل XML حقيقي، مش بمطابقة نصوص: المعيار إن
المستند **يتقرا** وإن القيمة توصل كنص مش كعنصر.
"""

import xml.etree.ElementTree as ET

import pytest

from app import generate_pf_xml


def _one(**over):
    row = {
        'id': 'abcdef1234567890',
        'reference_number': 'REF-1',
        'permit_number': 'P-1',
        'listing_type': 'sale',
        'property_type': 'apartment',
        'title': 'شقة',
        'description': 'وصف',
        'price': 100,
        'currency': 'AED',
        'area_sqft': 900,
        'bedrooms': 2,
        'bathrooms': 2,
        'location': 'Marina',
        'agents': {'full_name': 'A', 'email': 'a@b.c', 'phone': '+9714'},
        'images': [],
    }
    row.update(over)
    return row


def _parse(listings):
    """بيرجّع الشجرة — بيفشل صريح لو المستند مكسور."""
    xml = generate_pf_xml(listings)
    try:
        return ET.fromstring(xml)
    except ET.ParseError as e:
        pytest.fail(f'الـXML مكسور ({e}) — التغذية كلها هتترفض:\n{xml[:400]}')


# ─── حقن عبر الحقول اللي كانت خام ────────────────────────────────

@pytest.mark.parametrize('field,tag', [
    ('reference_number', 'reference_number'),
    ('permit_number', 'permit_number'),
])
def test_closing_tag_in_field_does_not_break_the_document(field, tag):
    """⚠️ الانحدار الأساسي."""
    payload = f'x</{tag}><injected>pwned</injected><{tag}>y'
    root = _parse([_one(**{field: payload})])

    assert root.find('.//injected') is None, (
        'الحقن أنشأ عنصر جديد — الـXML مكسور من جوّه.'
    )
    assert root.find(f'.//{tag}').text == payload, (
        'القيمة اتغيّرت — المفروض توصل كنص بالظبط.'
    )


def test_ampersand_does_not_break_the_document():
    """`&` لوحدها كيان غير صالح في XML — بتكسر المستند."""
    root = _parse([_one(permit_number='A & B')])
    assert root.find('.//permit_number').text == 'A & B'


@pytest.mark.parametrize('field,tag', [
    ('price', 'price'),
    ('area_sqft', 'size'),
    ('bedrooms', 'bedroom'),
    ('parking_spots', 'parking'),
])
def test_numeric_looking_fields_are_escaped_too(field, tag):
    """
    الأعمدة دي «رقمية» بالاسم — بس القاعدة بتقبل نص فيها.
    الافتراض إنها أرقام هو بالظبط اللي بيخلّيها تعدّي من غير تهريب.
    """
    root = _parse([_one(**{field: '<x>&'})])
    assert root.find(f'.//{tag}').text == '<x>&'


def test_agent_contact_is_escaped():
    """بيانات المندوب بتتعدّل من الواجهة — مش مصدر موثوق."""
    root = _parse([_one(agents={
        'full_name': 'A', 'email': 'a@b.c</email><x/>', 'phone': '&'})])
    assert root.find('.//x') is None
    assert root.find('.//agent/email').text == 'a@b.c</email><x/>'


# ─── الهروب من CDATA ─────────────────────────────────────────────

def test_single_cdata_terminator_is_stripped():
    root = _parse([_one(description='a]]>b')])
    assert root.find('.//description').text == 'ab'


def test_nested_cdata_terminator_cannot_reassemble():
    """
    ⚠️ `]]]]>>` كان بيتحوّل لـ`]]>` بعد استبدال واحد.

    يعني الاستبدال اللي المفروض يحمي كان **بيصنع** المُنهي.
    """
    root = _parse([_one(description='a]]]]>>b')])
    text = root.find('.//description').text
    assert ']]>' not in text, f'المُنهي رجع تاني: {text!r}'


def test_cdata_open_marker_is_stripped():
    root = _parse([_one(title='a<![CDATA[b')])
    assert '<![CDATA[' not in (root.find('.//title').text or '')


# ─── ما تكسرش الاستخدام العادي ───────────────────────────────────

def test_normal_arabic_listing_still_renders():
    root = _parse([_one(title='شقة فاخرة', description='إطلالة بحرية')])
    assert root.find('.//title').text == 'شقة فاخرة'
    assert root.find('.//description').text == 'إطلالة بحرية'


def test_multiple_listings_all_present():
    root = _parse([_one(reference_number='R1'), _one(reference_number='R2')])
    refs = [e.text for e in root.findall('.//reference_number')]
    assert refs == ['R1', 'R2']


def test_empty_feed_is_valid_xml():
    root = _parse([])
    assert root.tag == 'list'
