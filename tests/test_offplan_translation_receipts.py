"""Completed protected templates may be reused; uncertain paid calls may not."""
import json
from contextlib import contextmanager

import pytest
import core
import offplan_translation as translation
import openai_company_agents


@pytest.fixture
def receipt(monkeypatch):
    old = 'Damac Lagoon Views 11'
    state = {'status': 'completed', 'original': {translation.digest(old): old},
             'output': json.dumps({'items': {'t0': 'داماك لاغون فيوز ⟦N0⟧'}}),
             'cached': []}

    class Cursor:
        def execute(self, query, params):
            if query.startswith('INSERT INTO offplan_translation_batches'):
                self.row = None
            elif query.startswith('SELECT status,original,output'):
                assert params[0] == 'company-one'
                self.row = (state['status'], state['original'], state['output'])
            elif query.startswith('INSERT INTO offplan_translation_cache'):
                state['cached'].append(params)
            else:
                pytest.fail('Unexpected database operation: ' + query)

        def fetchone(self):
            return self.row

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    class Connection:
        def cursor(self):
            return Cursor()

    @contextmanager
    def connect():
        yield Connection()

    monkeypatch.setattr(translation, 'connection', connect)
    monkeypatch.setattr(core, 'get_tenant', lambda: 'company-one')
    monkeypatch.setattr(openai_company_agents, 'client', lambda *_: pytest.fail('Receipt reuse made a paid request'))
    return state


def test_completed_template_reuses_new_number_without_spend_or_receipt_changes(receipt):
    text = 'Damac Lagoon Views 12'
    key = translation.digest(text)
    before = {k: v for k, v in receipt.items() if k != 'cached'}
    values, cost = translation.translate_batch('company-one', {key: text})
    assert values == {key: 'داماك لاغون فيوز 12'} and cost == 0
    assert receipt['cached'] == [('company-one', key, text, values[key], translation.MODEL)]
    assert {k: v for k, v in receipt.items() if k != 'cached'} == before


@pytest.mark.parametrize('status', ['preparing', 'unknown', 'received', 'reviewed_partial'])
def test_uncertain_or_unvalidated_receipt_still_blocks_replay(receipt, status):
    receipt['status'] = status
    text = 'Damac Lagoon Views 12'
    with pytest.raises(RuntimeError, match='recorded attempt'):
        translation.translate_batch('company-one', {translation.digest(text): text})
    assert receipt['cached'] == []


@pytest.mark.parametrize('output', ['برج ⟦N1⟧', 'برج ⟦N0⟧ بخصم 10%', 'Tower ⟦N0⟧'])
def test_reused_output_passes_existing_numeric_and_arabic_guards(receipt, output):
    receipt['output'] = json.dumps({'items': {'t0': output}})
    text = 'Damac Lagoon Views 12'
    with pytest.raises(ValueError):
        translation.translate_batch('company-one', {translation.digest(text): text})
    assert receipt['cached'] == []


def test_receipt_must_match_the_exact_protected_template(receipt):
    receipt['original'] = {translation.digest('Different Tower 11'): 'Different Tower 11'}
    text = 'Damac Lagoon Views 12'
    with pytest.raises(ValueError, match='template'):
        translation.translate_batch('company-one', {translation.digest(text): text})
    assert receipt['cached'] == []


def test_receipt_cannot_cross_company(receipt):
    with pytest.raises(PermissionError):
        translation.translate_batch('company-two', {'key': 'Tower 12'})
    assert receipt['cached'] == []
