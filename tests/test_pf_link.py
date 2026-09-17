"""
لينكات Property Finder في رسايل العملاء — شوف pf_link.py.

⚠️ الرسالة الجاهزة هنا منقولة **بالحرف** من زرار واتساب في صفحة إعلان
حقيقي على Property Finder (١٧ سبتمبر ٢٠٢٦). لو اتغيّر شكلها هناك،
الاختبار ده مش هيعرف — اتأكد منها كل فترة من إعلان حقيقي.
"""
import pf_link
import bot_agents

PF_TEMPLATE = (
    'Hello,\nI would like to get more information about this property: \n \n'
    'Reference: 4Z898PE8SZPQKBTC046M88Y3YW\nType: Apartment\n'
    'Price: 127,000 AED/year \nLocation: Al Rayyana \n'
    'Link: https://www.propertyfinder.ae/to/144617102/en \n \n'
    'Any changes made to this message will result in the enquiry not being sent to the agent.'
)
LISTING = {
    'id': 'l-1', 'title': 'Spacious ~ Ready to move in', 'property_type': 'Apartment',
    'listing_type': 'rent', 'price': 127000, 'currency': 'AED', 'area_sqft': 1570,
    'bedrooms': 2, 'bathrooms': 3, 'location': 'Al Rayyana, Khalifa City, Abu Dhabi',
    'status': 'available', 'furnished': 'unfurnished',
    'reference_number': '4Z898PE8SZPQKBTC046M88Y3YW',
    'features': {'pf_id': '144617102', 'price_period': 'yearly'},
}


def test_whatsapp_template_from_property_finder():
    hit = pf_link.find(PF_TEMPLATE)
    assert hit['pf_id'] == '144617102'
    assert hit['reference'] == '4Z898PE8SZPQKBTC046M88Y3YW'
    assert hit['listing_type'] == 'rent'


def test_full_listing_url():
    hit = pf_link.find('شفت ده https://www.propertyfinder.ae/en/plp/buy/villa-for-sale-abu-dhabi-'
                       'yas-island-yas-acres-133408010.html لسه متاح؟')
    assert hit['pf_id'] == '133408010'
    assert hit['listing_type'] == 'sale'
    assert 'yas' in hit['slug']


def test_short_link_alone():
    assert pf_link.find('propertyfinder.ae/to/144603174')['pf_id'] == '144603174'


def test_normal_messages_are_not_property_finder():
    assert pf_link.find('عايز شقة في الريم بميزانية ١٠٠ ألف') is None
    # «Reference:» من غير Property Finder ممكن تكون رقم فاتورة
    assert pf_link.find('Reference: INV-2201 please check the payment') is None


def test_known_listing_gives_real_details(fake_supabase):
    fake_supabase.set_table_default('listings', [LISTING])
    hit = pf_link.find(PF_TEMPLATE)
    text = pf_link.describe(pf_link.lookup(fake_supabase, hit), hit)
    assert '127,000' in text and 'في السنة' in text
    assert 'غرف النوم: 2' in text
    assert 'متاح' in text


def test_unknown_listing_never_gets_a_price(fake_supabase):
    """⚠️ إعلان مش عندنا: ممنوع البوت يطلع بسعر — مفيش مصدر ليه."""
    fake_supabase.set_table_default('listings', [])
    hit = pf_link.find('https://www.propertyfinder.ae/en/plp/rent/apartment-for-rent-abu-dhabi-'
                       'al-reem-island-marina-rise-tower-144603174.html')
    text = pf_link.describe(pf_link.lookup(fake_supabase, hit), hit)
    assert 'مش موجود في إعلاناتنا' in text
    assert 'متقولش سعر' in text
    assert not any(ch.isdigit() for ch in text.split('من اللينك')[0])


def test_bot_context_includes_the_listing(fake_supabase, monkeypatch):
    monkeypatch.setattr(bot_agents, 'company_knowledge', lambda: '')
    fake_supabase.set_table_default('listings', [LISTING])
    ctx = bot_agents._bot_context(fake_supabase, 'yusuf', PF_TEMPLATE, {})
    assert 'Property Finder' in ctx and '127,000' in ctx


def test_lead_note_carries_the_listing():
    import inspect
    src = inspect.getsource(bot_agents._create_lead_from_bot)
    assert "_pf_listing" in src and 'Property Finder' in src
