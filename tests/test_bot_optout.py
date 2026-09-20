"""
طلب إيقاف الرسايل — التزام تنظيمي مش تحسين تجربة.

⚠️ ليه ده في الكود مش في البرومبت: الامتثال لطلب «متبعتليش» في
الإمارات مطلب تنظيمي. لو اتساب للموديل يقرره، يبقى الامتثال
**احتمالي** — هيصيب معظم الوقت، والباقي بيبقى شركة بتبعت لحد
قال «لا تراسلني». شرط `if` مايغلطش؛ المصنّف بيغلط.

الموديل لسه طبقة تانية (`sender: opt_out`)، بس الكود هو الضمانة.

⚠️ الاختبارات دي لازم تثبت إنها تقدر تفشل: قسم «مايتفهمش رفض»
بيمنع إن أي حارس فاضي ينجح — لو الدالة رجّعت True دايماً، الاختبارات
دي هتسقط.
"""

import bot_agents


# ── لازم تتفهم كرفض ──

def test_english_remove_me():
    assert bot_agents._is_opt_out('remove me')


def test_english_take_me_off_list():
    assert bot_agents._is_opt_out('take me off your list')


def test_arabic_la_turasilni():
    assert bot_agents._is_opt_out('لا تراسلني')


def test_arabic_shilni_men_el_qaema():
    assert bot_agents._is_opt_out('شيلني من القايمة')


def test_arabic_balash_teb3atli():
    assert bot_agents._is_opt_out('بلاش تبعتلي')


def test_arabic_aw3a_teb3atli():
    assert bot_agents._is_opt_out('أوعى تبعتلي تاني')


def test_arabic_sibni_fi_hali():
    assert bot_agents._is_opt_out('سيبني في حالي')


def test_arabic_matklemnish():
    assert bot_agents._is_opt_out('ماتكلمنيش تاني')


def test_english_leave_me_alone():
    assert bot_agents._is_opt_out('leave me alone')


def test_english_no_more_messages():
    assert bot_agents._is_opt_out('no more messages please')


def test_arabic_kafaya_rasayel():
    assert bot_agents._is_opt_out('كفاية رسايل')


def test_still_catches_original_terms():
    for t in ('stop', 'unsubscribe', 'متبعتليش', 'وقف الرسايل'):
        assert bot_agents._is_opt_out(t), t


# ── مايتفهمش رفض (الحارس لازم يفضل يقدر يفشل) ──

def test_customer_asking_normally_is_not_opt_out():
    assert not bot_agents._is_opt_out('عايز أشوف شقة في مارينا')


def test_not_interested_in_one_unit_is_not_opt_out():
    """«مش مهتم بالفيلا دي، عندك شقة؟» — ده عميل بيفاوض مش رافض."""
    assert not bot_agents._is_opt_out('مش مهتم بالفيلا دي، عندك شقة أحسن؟')


def test_word_stop_inside_a_sentence_is_not_opt_out():
    assert not bot_agents._is_opt_out(
        'I saw the project near the bus stop, can you send details?')


def test_empty_is_not_opt_out():
    assert not bot_agents._is_opt_out('')
