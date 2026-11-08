"""Incremental, version-preserving offsite files backup without a local archive.

Copy never deletes destination files. Replaced versions remain in uploads-history.
Only a successful content check records success. Credentials stay in rclone's config.
"""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import re
import subprocess


def backup(source,remote,state,*,encrypted=True,run=subprocess.run):
    source=Path(source).resolve()
    if not source.is_dir() or source==Path(source.anchor):
        raise ValueError('An existing dedicated uploads directory is required')
    if not re.fullmatch(r'[A-Za-z0-9_-]+:[^\r\n]+',remote):
        raise ValueError('A configured remote backup directory is required')
    state=Path(state).resolve()
    if state.is_relative_to(source):
        raise ValueError('Backup status must live outside the source tree')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    remote=remote.rstrip('/')
    record={'started_at':stamp,'ok':False,'phase':'copy','mode':'incremental-versioned',
            'destination':remote+'/uploads-current','history':remote+'/uploads-history/'+stamp}
    state.parent.mkdir(parents=True,exist_ok=True)
    def save():
        temp=state.with_suffix('.tmp')
        temp.write_text(json.dumps(record,indent=2),encoding='utf-8')
        temp.replace(state)
    save()
    common=['--checkers','8','--stats','60s','--stats-one-line','--stats-log-level','NOTICE','--log-level','NOTICE',
            '--exclude','/_system/backup_status.json']
    try:
        run(['rclone','copy',str(source),record['destination'],'--backup-dir',record['history'],
             '--transfers','16','--buffer-size','1M','--b2-chunk-size','8M',*common],check=True)
        record['phase']='verify';save()
        command=['rclone','cryptcheck' if encrypted else 'check',str(source),record['destination'],'--one-way',*common]
        if not encrypted:command.append('--download')
        run(command,check=True)
        record.update(ok=True,phase='verified',finished_at=datetime.now(timezone.utc).isoformat())
    except (OSError,subprocess.CalledProcessError) as exc:
        record.update(phase='failed',error_type=type(exc).__name__)
        save()
        raise
    save()
    return record


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True)
    p.add_argument('--remote',required=True)
    p.add_argument('--state',required=True)
    p.add_argument('--unencrypted',action='store_true')
    args=p.parse_args()
    try:
        print(json.dumps(backup(args.source,args.remote,args.state,encrypted=not args.unencrypted)))
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        print(json.dumps({'ok':False,'error_type':type(exc).__name__}))
        raise SystemExit(1) from None
