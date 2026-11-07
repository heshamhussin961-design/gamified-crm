import pytest
import offplan_catalog as catalog
from tests.test_offplan_catalog import snapshot


@pytest.mark.parametrize('value,expected',[(None,None),('TBD',None),('2025-Q4',None),('2025-02-29',None),('2024-02-29','2024-02-29'),('2026-11-07T12:00:00Z','2026-11-07')])
def test_only_real_source_calendar_dates_are_used(value,expected):
 assert catalog.source_date(value)==expected


def test_construction_and_sale_remain_independent_and_import_time_is_not_start_date():
 row=snapshot();p=row['sections']['project']['data'];p.update(status='under_construction',sale_status='out_of_stock',construction_start_date=None,construction_end_date='2028-09-30')
 result=catalog.normalize(row)
 assert result['source_sale_status']=='out_of_stock' and result['source_construction_status']=='under_construction'
 assert result['source_construction_start'] is None and result['handover_date']=='2028-09-30'


@pytest.mark.parametrize('params',[{'date_field':'source_synced_at'},{'sort_order':'desc; DROP TABLE offplan_projects'},{'date_from':'2025-02-29'},{'date_from':'2026-12-31','date_to':'2026-01-01'},{'date_to':'2026-01-01T00:00:00'}])
def test_invalid_filter_cannot_query_or_change_data(monkeypatch,params):
 monkeypatch.setattr(catalog,'connection',lambda:pytest.fail('Invalid date filter reached the database'))
 with pytest.raises(ValueError):catalog.search('owner',**params)
