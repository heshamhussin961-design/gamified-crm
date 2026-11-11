import csv
import io
from decimal import Decimal
import pytest
import market_data as m


def dari_csv(rows=None):
    row=dict.fromkeys(m.DARI_COLUMNS,'')
    row.update({'Sale Application Date':'2026-11-09','Project Name':'Gardenia Bay','Property Sale Price (AED)':'2425000.00','Property Sold Area (SQM)':'108.96','Property Sold Share':'1.0000','Sale Application Type':'off-plan'})
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=m.DARI_COLUMNS);w.writeheader();w.writerows(rows or [row,row]);return f.getvalue().encode()


def test_official_export_keeps_duplicate_looking_sales_and_precision():
    rows=m.parse_dari(dari_csv())
    assert len(rows)==2 and rows[0]==rows[1]
    assert rows[0]['price_aed']==Decimal('2425000.00') and rows[0]['area_sqm']==Decimal('108.96')
    assert rows[0]['plot_sqm'] is None and rows[0]['share']==1


@pytest.mark.parametrize('value',['nan','inf','-2','word','100000000000000000'])
def test_no_invalid_or_nonfinite_prices(value):
    with pytest.raises(ValueError):m.number(value)


def test_unknown_columns_truncated_row_and_corrupt_date_fail_closed():
    with pytest.raises(ValueError):m.parse_dari(b'Project,Price\nExample,100')
    with pytest.raises(ValueError):m.parse_dari(dari_csv().replace(b'2026-11-09',b'2026-99-09'))
    with pytest.raises(ValueError):m.parse_dari(dari_csv()+b'extra,invalid\n')


def test_dxb_preserves_source_unit_and_uses_exact_conversion():
    cells=['Tower, Downtown Dubai\nReady Apartment, Floor 15No.','AED\n26,000,000\nAED 5,023 /sqft','5,176 sqft\n4 Beds','10, Nov 2026\nIndividual (1 Time)','History']
    r=m.parse_dxb({'rows':[cells]})[0]
    assert r['project']=='Tower' and r['district']=='Downtown Dubai' and r['sale_date']=='2026-11-10'
    assert r['area_sqm']==Decimal('5176')*Decimal('0.09290304')
    assert r['sequence']=='' and r['original']['seller_category']=='individual' and r['share'] is None and r['original']['visible_cells']==cells
    with pytest.raises(ValueError):m.parse_dxb({'rows':[['bad']]})


def test_filter_injection_tenant_and_actual_sale_date_constraints():
    org='00000000-0000-0000-0000-000000000001'
    where,params=m.filters(org,{'project':"x' OR true --",'q':'%_','date_from':'2026-01-01'})
    assert 'organization_id=%s' in where and 'sale_date>=%s' in where
    assert "x' OR true --" not in where and params.count(org)==2 and r'%\%\_%' in params
    with pytest.raises(ValueError):m.filters('',{})
    with pytest.raises(ValueError):m.filters(org,{'source':'invented'})
    with pytest.raises(ValueError):m.filters(org,{'date_from':'2027-01-01','date_to':'2026-01-01'})


def test_dxb_plot_without_construction_status_is_not_lost_or_classified():
    cells=['Hayat, Dubai South\nPlotNo.','AED\n1,000,000\nAED 200 /sqft','5,000 sqft','10, Nov 2026\nDeveloper','History']
    row=m.parse_dxb({'rows':[cells]})[0]
    assert row['property_type']=='plot' and row['sale_type']=='' and row['sequence']==''
    assert row['original']['seller_category']=='developer'


def test_full_export_needs_matching_source_total():
    args=dict(org='00000000-0000-0000-0000-000000000001',source='dari',rows=m.parse_dari(dari_csv()),captured_at='2026-01-01T00:00:00+00:00',digest='a'*64,coverage='full_export')
    with pytest.raises(ValueError,match='count'):m.import_snapshot(**args,source_total=3)
    with pytest.raises(ValueError,match='verified'):m.import_snapshot(**args)
