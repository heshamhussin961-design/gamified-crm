from types import SimpleNamespace
import pytest
from deploy.server.check_build_space import ensure


def test_sufficient_space_does_not_clean_anything():
    assert ensure('/fixture',minimum=8,usage=lambda _:SimpleNamespace(free=9),run=lambda *a,**k:pytest.fail('Unnecessary cleanup'))==9


def test_cleanup_targets_only_unused_builder_cache():
    sizes=iter([7,10]);calls=[]
    result=ensure('/fixture',minimum=8,usage=lambda _:SimpleNamespace(free=next(sizes)),run=lambda *a,**k:calls.append((a,k)))
    assert result==10 and len(calls)==1
    assert calls[0][0][0]==['docker','builder','prune','-f']
    assert calls[0][1]['check']


def test_still_insufficient_space_stops_release():
    with pytest.raises(RuntimeError,match='application and data retained'):
        ensure('/fixture',minimum=8,usage=lambda _:SimpleNamespace(free=3),run=lambda *a,**k:None)
