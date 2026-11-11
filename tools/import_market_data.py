"""Import a verified public browser export. No login, secrets, network or model calls."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import market_data as market


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--organization',required=True);p.add_argument('--source',choices=list(market.SOURCES),required=True)
    p.add_argument('--file',required=True);p.add_argument('--captured-at',required=True)
    p.add_argument('--source-total',type=int);p.add_argument('--full-export',action='store_true')
    p.add_argument('--apply',action='store_true')
    a=p.parse_args();content=Path(a.file).read_bytes()
    rows=market.parse_dari(content) if a.source=='dari' else market.parse_dxb(json.loads(content))
    receipt={'source':a.source,'rows':len(rows),'sha256':market.checksum(content),'date_from':min(r['sale_date'] for r in rows),'date_to':max(r['sale_date'] for r in rows)}
    if a.apply:
        receipt.update(market.import_snapshot(a.organization,a.source,rows,captured_at=a.captured_at,digest=receipt['sha256'],source_total=a.source_total,
            coverage='full_export' if a.full_export else 'visible_sample',summary={'date_from':receipt['date_from'],'date_to':receipt['date_to']}))
    print(json.dumps(receipt))


if __name__=='__main__': main()
