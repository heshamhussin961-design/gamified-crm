"""Run the legacy ledger functions with an offline DOM and stubbed transport."""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(not shutil.which('node'), reason='Node required for legacy browser logic')
def test_legacy_ledger_cash_permissions_and_safe_retries():
    file = Path(__file__).parents[1] / 'static/js/app/06-accounts-integrations.js'
    code = file.read_text(encoding='utf8').split('function exportAccountsCsv')[0]
    stub = """
        const assert = require('node:assert/strict');
        const window = {};
        const fields = {};
        const $ = k => fields[k] ??= {value:'',reset(){},classList:{add(){},remove(){}}};
        const document = {getElementById:id => $('#'+id),querySelector:$};
        const esc = String, __on = () => '', toast = () => {};
        const _fmtAED = n => Math.round(n).toString();
        const calls = [];
        const api = async (url, opts) => {
            calls.push(opts);
            throw new Error('transport failure after save');
        };
    """
    actions = """
        (async () => {
            for (const [open, save] of [[showRevenueModal, submitRevenue],[showExpenseModal, submitExpense]]) {
                calls.length = 0;
                const ev={preventDefault(){}};
                open();
                await Promise.all([save(ev),save(ev)]);
                assert.equal(calls.length, 1);
                const key = calls[0].body.request_key;
                assert.equal(key.length, 36);
                await save(ev);
                assert.equal(calls[1].body.request_key,key);
                open();
                await save(ev);
                assert.notEqual(calls[2].body.request_key,key);
            }
            const rows = [
                {id:'linked',transaction_id:'deal',status:'pending',amount:100.05,paid_amount:30.03},
                {id:'reversal',reversed_transaction_id:'gone',status:'cancelled',amount:900},
                {id:'manual',status:'paid',amount:10.01},
            ];
            _acc.revData={revenues:rows,can_write:true};
            const rendered = _ledgerRows(rows,'revenue','entry_date');
            assert.equal((rendered.body.match(/<button/g)||[]).length,2);
            assert.ok(rendered.body.includes('30.03'));
            const kpi = $('#acc-rev-kpis').innerHTML;
            for (const amount of ['110.06','40.04','70.02']) assert.ok(kpi.includes(amount));
            assert.equal(rendered.shown,110.06);
            _acc.revData.can_write=false;
            assert.ok(!_ledgerRows(rows,'revenue','entry_date').body.includes('<button'));
            rows[0].payment_method='cash';
            $('#rev-method-filter').value='cash';
            const exported=_ledgerExportRows('revenue',false);
            assert.equal(exported.total,100.05);
            assert.ok(exported.rows[0].join(' ').includes('30.03'));
        })().catch(err => {console.error(err);process.exitCode=1});
    """
    subprocess.run(['node'], input=stub + code + actions, text=True, encoding='utf8',
                   check=True, timeout=15)
