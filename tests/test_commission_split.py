"""
تقسيم العمولة بين الشريكين لازم **يقفل**.

⚠️ الطريقة القديمة كانت بتحسب كل نصيب لوحده بـ `float`:

    agent   = round(commission * a_pct / 100, 2)
    partner = round(commission * pt_pct / 100, 2)

المجموع كان بيطلع مخالف للعمولة في **١٦٨٤٤ حالة من ٢٨ ألف**. أوضح
مثال: عمولة ٠.٠١ بقسمة ٥٠/٥٠ كانت بتدّي الاتنين ٠.٠١ — الدفتر
بيوزّع ضعف اللي عنده.

الاختبار ده بيثبت إن المجموع صح، وكمان إنه **يقدر يفشل**: فيه
`test_old_float_method_really_was_broken` بينفّذ الطريقة القديمة
ويتأكد إنها بتغلط فعلًا. من غيره الاختبار ده ممكن يكون بيمرّ
على أي حاجة.
"""

from decimal import ROUND_HALF_UP, Decimal

import pytest

from modules.accounting import _money, _q2, _split_two_ways


def _exact(total):
    return Decimal(str(total)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


# ── المجموع لازم يساوي الإجمالي ──

@pytest.mark.parametrize('total', ['0.01', '0.15', '1', '999.99', '1850000.55', '7.005'])
@pytest.mark.parametrize('a_pct', ['50', '33.33', '66.67', '12.5', '1', '99', '0', '100'])
def test_two_shares_always_sum_to_the_commission(total, a_pct):
    a, b = _split_two_ways(total, a_pct, Decimal('100') - Decimal(a_pct))
    assert a + b == _exact(total)


def test_one_cent_fifty_fifty_does_not_duplicate_itself():
    """الحالة اللي كشفت العيب: قرش واحد مايتقسمش لقرشين."""
    a, b = _split_two_ways('0.01', '50', '50')
    assert (a, b) == (Decimal('0.01'), Decimal('0.00'))
    assert a + b == Decimal('0.01')


def test_sweep_of_many_amounts_reconciles():
    bad = 0
    for cents in range(1, 200_000, 7):
        total = Decimal(cents) / 100
        for a_pct in ('33.33', '66.67', '50', '12.5', '17.5'):
            a, b = _split_two_ways(total, a_pct, Decimal('100') - Decimal(a_pct))
            if a + b != _exact(total):
                bad += 1
    assert bad == 0


# ── النسب اللي مابتكمّلش ١٠٠ (الشركة واخدة نصيب) ──

def test_shares_that_do_not_total_100_are_left_alone():
    """٤٠/٤٠ يعني الشركة واخدة ٢٠ — مفيش «باقي» نوزّعه على حد."""
    a, b = _split_two_ways('100', '40', '40')
    assert (a, b) == (Decimal('40.00'), Decimal('40.00'))


# ── مدخلات وحشة مالازمش تكسّر ──

@pytest.mark.parametrize('junk', [None, '', 'abc', {}])
def test_junk_amount_becomes_zero_instead_of_raising(junk):
    assert _money(junk) == Decimal('0')


def test_rounding_is_half_up_not_bankers():
    """بايثون بيقرّب ٢.٥ لـ ٢ افتراضيًا. الفلوس مابتتحسبش كده."""
    assert _q2(Decimal('0.125')) == Decimal('0.13')
    assert _q2(Decimal('0.135')) == Decimal('0.14')


# ── إثبات إن الاختبار يقدر يفشل ──

def test_old_float_method_really_was_broken():
    """
    لو ده نجح، يبقى الاختبارات اللي فوق بتقيس حاجة حقيقية.
    لو فشل، يبقى إحنا بنختبر الهوا.
    """
    mismatches = 0
    for cents in range(1, 20_000, 7):
        total = cents / 100
        agent = round(total * 50 / 100, 2)
        partner = round(total * 50 / 100, 2)
        if abs((agent + partner) - round(total, 2)) > 0.005:
            mismatches += 1
    assert mismatches > 0, 'الطريقة القديمة المفروض كانت بتغلط — راجع الاختبار'
