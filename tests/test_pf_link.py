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


# ── مقارنة السوق: «لقطة» لازم تبقى رقم مش رأي (deal_score.py) ──

MARKET = {
    'area_id': 279, 'area_name': 'Al Reem Island', 'city': 'Abu Dhabi',
    'listing_type': 'rent', 'bedrooms': 2, 'property_type': 'apartment',
    'sample_size': 28, 'median_ppsf': 95.0, 'p25_ppsf': 80.0, 'p75_ppsf': 110.0,
    'median_price': 150000, 'sampled_at': '2026-09-17T00:00:00Z',
}
REEM_RENT = {
    'title': 'Sea view', 'property_type': 'Apartment', 'listing_type': 'rent',
    'price': 98000, 'currency': 'AED', 'area_sqft': 1400, 'bedrooms': 2, 'bathrooms': 2,
    'location': 'Sea Side Tower, Al Reem Island', 'district': 'Al Reem Island',
    'status': 'available', 'features': {'pf_id': '120194813', 'pf_area_id': 279},
}


def test_below_market_listing_is_called_a_deal(fake_supabase):
    import deal_score
    fake_supabase.set_table_default('market_index', [MARKET])
    r = deal_score.score(fake_supabase, REEM_RENT)          # 70/قدم مقابل وسيط 95
    assert r['pct'] < -25 and r['label'] == 'لقطة'
    assert 'أسعار معروضة مش أسعار تعاقد' in deal_score.line(r)


def test_normal_price_is_not_called_a_deal(fake_supabase):
    import deal_score
    fake_supabase.set_table_default('market_index', [MARKET])
    normal = {**REEM_RENT, 'price': 133000}                  # 95/قدم = الوسيط
    assert deal_score.score(fake_supabase, normal)['label'] == 'في حدود السوق'


def test_too_good_to_be_true_is_flagged_not_sold(fake_supabase):
    """⚠️ −٥٠٪ مش لقطة — دي وحدة محتاجة حد يتأكد منها قبل ما يوعد عميل."""
    import deal_score
    fake_supabase.set_table_default('market_index', [MARKET])
    weird = {**REEM_RENT, 'price': 60000}
    assert deal_score.score(fake_supabase, weird)['label'] == 'أرخص بكتير من السوق — يتأكد منه'


def test_no_market_reference_means_no_claim(fake_supabase):
    """مفيش عينة كفاية → مفيش كلام عن السوق أصلاً."""
    import deal_score
    fake_supabase.set_table_default('market_index', [{**MARKET, 'sample_size': 3}])
    assert deal_score.score(fake_supabase, REEM_RENT) is None
    assert deal_score.line(None) == ''


def test_agent_context_carries_the_market_comparison(fake_supabase, monkeypatch):
    monkeypatch.setattr(bot_agents, 'company_knowledge', lambda: '')
    fake_supabase.set_table_default('listings', [REEM_RENT])
    fake_supabase.set_table_default('market_index', [MARKET])
    ctx = bot_agents._bot_context(fake_supabase, 'yusuf', 'propertyfinder.ae/to/120194813', {})
    assert 'مقارنة بالسوق' in ctx and 'لقطة' in ctx


# ── لينك بره إعلاناتنا: بيتفتح لايف عبر بروكسي، وبيتقال إنه مش عندنا ──

def test_without_proxy_no_live_fetch_and_no_invented_price(fake_supabase, monkeypatch):
    """⚠️ مفيش بروكسي = مفيش فتح = **مفيش سعر**. البوت مايخمّنش."""
    import pf_fetch
    monkeypatch.delenv('PF_PROXY_URL', raising=False)
    fake_supabase.set_table_default('listings', [])
    assert pf_fetch.is_enabled() is False
    hit = pf_link.find('https://www.propertyfinder.ae/en/plp/rent/villa-for-rent-dubai-99999999.html')
    row, ours = pf_link.resolve(fake_supabase, hit)
    assert row is None and ours is False
    assert 'متقولش سعر' in pf_link.describe(row, hit, fake_supabase, ours)


def test_our_own_listing_never_burns_proxy_traffic(fake_supabase, monkeypatch):
    """إعلاننا بيتقرا من القاعدة — مايروحش للبروكسي أصلاً."""
    import pf_fetch
    monkeypatch.setenv('PF_PROXY_URL', 'http://user:pass@proxy.example:1234')
    called = []
    monkeypatch.setattr(pf_fetch, 'fetch_listing', lambda u: called.append(u))
    fake_supabase.set_table_default('listings', [LISTING])
    row, ours = pf_link.resolve(fake_supabase, pf_link.find(PF_TEMPLATE))
    assert ours is True and row['title'] == LISTING['title']
    assert called == []


def test_other_broker_listing_is_labelled_not_ours(fake_supabase, monkeypatch):
    """
    ⚠️ إعلان وسيط تاني: البوت لازم يقول إنه مش عندنا. لو اتكلم عنه كإنه
    إعلاننا، العميل بيطلب معاينة لوحدة مش في إيدنا.
    """
    import pf_fetch
    monkeypatch.setenv('PF_PROXY_URL', 'http://user:pass@proxy.example:1234')
    other = {**LISTING, 'title': 'Other broker unit',
             'features': {'pf_id': '9999999', 'broker': 'Another Real Estate', 'pf_area_id': 279}}
    monkeypatch.setattr(pf_fetch, 'fetch_listing', lambda u: other)
    fake_supabase.set_table_default('listings', [])
    hit = pf_link.find('https://www.propertyfinder.ae/to/9999999')
    row, ours = pf_link.resolve(fake_supabase, hit)
    assert ours is False and row is other
    text = pf_link.describe(row, hit, fake_supabase, ours)
    assert 'مش من إعلاناتنا' in text and 'Another Real Estate' in text
    assert 'متقولش إنه عندنا' in text
