"""
الحارس اللي بيمنع تشغيل أكتر من شركة والعزل مقفول.

`MULTI_TENANT` بيقرا من متغير بيئة وافتراضيه `0`. يعني متغير واحد
منسي في `.env` كان بيطفّي طبقة العزل بالكامل — والنظام يشتغل عادي
من غير أي علامة. الاختبارات دي بتثبت إن ده بقى **مستحيل**: القاعدة
نفسها بتتسأل، ولو فيها أكتر من شركة والعزل مقفول، الطلب بيترفض.

⚠️ فيه اختبار هنا بيثبت إن الحارس **مش** بيرفض في النشر بشركة
واحدة. من غيره، حارس بيرفض كل حاجة كان هينجح في باقي الاختبارات
وهو كاسر النظام.
"""
import pytest

import core


class _FakeOrgs:
    """بيقلّد `db_client.db` بعدد شركات محدّد — أو بعطل."""

    def __init__(self, count, boom=False):
        self._count = count
        self._boom = boom

    def table(self, name):
        assert name == 'organizations'
        return self

    def select(self, *a, **k):
        return self

    def limit(self, *a, **k):
        return self

    def execute(self):
        if self._boom:
            raise RuntimeError('القاعدة مش رادّة')
        return type('R', (), {'data': [{'id': i} for i in range(self._count)]})()


@pytest.fixture(autouse=True)
def _reset_check():
    """الفحص بيتخزّن مرة واحدة لكل عملية — لازم يتصفّر بين الاختبارات."""
    core._tenant_mode_checked = False
    yield
    core._tenant_mode_checked = False


def _use(monkeypatch, fake):
    monkeypatch.setattr(core.db_client, 'db', fake, raising=False)


# ═══════════ بيرفض ═══════════

def test_unsafe_when_many_orgs_and_isolation_off(monkeypatch):
    monkeypatch.setattr(core, 'MULTI_TENANT', False, raising=False)
    _use(monkeypatch, _FakeOrgs(2))
    assert core.tenant_mode_is_unsafe() is True


# ═══════════ بيعدّي ═══════════

def test_safe_with_single_org(monkeypatch):
    """النشر الحالي بشركة واحدة لازم مايتأثرش خالص."""
    monkeypatch.setattr(core, 'MULTI_TENANT', False, raising=False)
    _use(monkeypatch, _FakeOrgs(1))
    assert core.tenant_mode_is_unsafe() is False


def test_safe_when_isolation_is_on(monkeypatch):
    """العزل شغّال — عدد الشركات مالوش لازمة، ومفيش استعلام أصلاً."""
    monkeypatch.setattr(core, 'MULTI_TENANT', True, raising=False)
    _use(monkeypatch, _FakeOrgs(9))
    assert core.tenant_mode_is_unsafe() is False


def test_db_failure_does_not_block_requests(monkeypatch):
    """
    عطل مؤقت في القاعدة مايتحوّلش لتعطيل كامل للنظام.

    الفشل مقفول **بس لما نتأكد** — مش لما منعرفش.
    """
    monkeypatch.setattr(core, 'MULTI_TENANT', False, raising=False)
    _use(monkeypatch, _FakeOrgs(5, boom=True))
    assert core.tenant_mode_is_unsafe() is False


# ═══════════ الفحص بيجري مرة واحدة بس ═══════════

def test_result_is_cached_after_first_check(monkeypatch):
    monkeypatch.setattr(core, 'MULTI_TENANT', False, raising=False)
    fake = _FakeOrgs(2)
    _use(monkeypatch, fake)
    assert core.tenant_mode_is_unsafe() is True

    # القاعدة بقت شركة واحدة — النتيجة المخزّنة هي اللي تفضل،
    # عشان مانعملش استعلام مع كل طلب موثّق.
    _use(monkeypatch, _FakeOrgs(1))
    assert core.tenant_mode_is_unsafe() is True
