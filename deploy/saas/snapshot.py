"""Consistent, private local backup/recovery for the new dedicated-company template.

The application and Auth pause while DB/files are captured, then resume even on
failure. Recovery always creates a NEW private instance; existing data are never
overwritten. This does not constitute an offsite backup.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tarfile

from deploy.saas.provision import run,service_stack,retain_image

CONFIG_FILES=('.env','app.env','bootstrap.env','owner-access.json','nginx.conf','status.json','compose.json','tls/key.pem','tls/cert.pem')


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def state_of(instance):
    instance=Path(instance).resolve();state=json.loads((instance/'status.json').read_text())
    if not re.fullmatch(r'[a-z][a-z0-9-]{2,30}',state['slug']) or instance.name!=state['slug']:
        raise ValueError('Dedicated instance identity mismatch')
    if state['status']!='ready_private_acceptance':raise ValueError('Instance is not ready')
    compose=json.loads((instance/'compose.json').read_text())
    if set(compose['services'])!={'postgres','auth','postgrest','app','edge','worker'}:
        raise ValueError('Only the dedicated-company service template is supported')
    if compose['services']['edge']['ports']!=['127.0.0.1:${APP_PORT}:443']:
        raise ValueError('Only private dedicated instances are supported')
    return instance,state,compose


def binary_run(label,args,destination,*,cwd=None,input=None):
    with destination.open('xb') as output:
        destination.chmod(0o600)
        result=subprocess.run(args,cwd=cwd,input=input,stdout=output,stderr=subprocess.PIPE,timeout=1800)
    if result.returncode:raise RuntimeError(label+' failed; private diagnostic output was not printed')


def backup(instance,destination):
    instance,state,config=state_of(instance);destination=Path(destination).resolve()
    if destination.exists() or destination.is_relative_to(instance):
        raise ValueError('Backup requires a new directory outside the installation')
    retained_image=retain_image(state['app_image'])
    if any(p.is_symlink() for p in (instance/'uploads').rglob('*')):
        raise ValueError('Upload symlinks need review before backup')
    bytes_needed=sum(p.stat().st_size for p in (instance/'uploads').rglob('*') if p.is_file())
    compose=['docker','compose','-p',state['slug'],'-f',str(instance/'compose.json')]
    db_size=int(run('Read DB size',compose+['exec','-T','postgres','psql','-U','bootstrap','-d','tenant','-At','-c',"SELECT pg_database_size('tenant')"],cwd=instance).strip())
    if shutil.disk_usage(destination.parent).free<bytes_needed+db_size*2+1024**3:
        raise ValueError('Not enough space for a complete local snapshot and reserve')
    destination.mkdir(mode=0o700)
    receipt={'complete':False,'organization_id':state['organization_id'],'source_commit':state.get('candidate_commit'),'retained_image':retained_image,'started_at':datetime.now(timezone.utc).isoformat(),'offsite':False}
    def save():(destination/'receipt.json').write_text(json.dumps(receipt,indent=2))
    save()
    paused=['edge','app','worker','auth','postgrest']
    try:
        run('Pause company writers',compose+['stop',*paused],cwd=instance)
        binary_run('Database snapshot',compose+['exec','-T','postgres','pg_dump','-U','bootstrap','-d','tenant','-Fc','--create'],destination/'database.dump',cwd=instance)
        binary_run('Private database role snapshot',compose+['exec','-T','postgres','pg_dumpall','-U','bootstrap','--roles-only'],destination/'roles.sql',cwd=instance)
        with tarfile.open(destination/'uploads.tar','w',dereference=True) as tar:tar.add(instance/'uploads',arcname='uploads')
        settings=destination/'configuration';settings.mkdir(mode=0o700)
        for name in CONFIG_FILES:
            target=settings/name;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(instance/name,target);target.chmod(0o600)
        source=Path(config['services']['app']['volumes'][0].split(':/app:ro')[0])
        ui=Path(config['services']['edge']['volumes'][2].split(':/usr/share/nginx/html/app:ro')[0])
        shutil.copytree(source,destination/'source',ignore=shutil.ignore_patterns('__pycache__','.pytest_cache','uploads','.git','.env'))
        shutil.copytree(ui,destination/'ui')
        receipt['files']={str(p.relative_to(destination)):digest(p) for p in sorted(destination.rglob('*')) if p.is_file() and p.name!='receipt.json'}
        receipt.update(complete=True,finished_at=datetime.now(timezone.utc).isoformat(),uploads_bytes=bytes_needed,database_bytes=db_size)
        save()
    finally:
        run('Resume company services',compose+['up','-d'],cwd=instance,timeout=360)
    return receipt


def verify_snapshot(snapshot):
    snapshot=Path(snapshot).resolve();receipt=json.loads((snapshot/'receipt.json').read_text())
    if receipt.get('complete') is not True or not isinstance(receipt.get('files'),dict):
        raise ValueError('Snapshot is incomplete')
    expected={'database.dump','roles.sql','uploads.tar','configuration/status.json','source/app.py','ui/index.html'}
    if not expected.issubset(receipt['files']):raise ValueError('Snapshot misses required components')
    for name,checksum in receipt['files'].items():
        target=(snapshot/name).resolve()
        if not target.is_relative_to(snapshot) or not target.is_file() or digest(target)!=checksum:
            raise ValueError('Snapshot path or content checksum failed')
    return receipt


def recover(snapshot,target,port):
    snapshot=Path(snapshot).resolve();target=Path(target).resolve();receipt=verify_snapshot(snapshot)
    if target.exists():raise ValueError('Recovery never overwrites an existing installation')
    slug=target.name
    if not re.fullmatch(r'[a-z][a-z0-9-]{2,30}',slug) or not 1024<=port<=65535:raise ValueError('Invalid recovery target or port')
    saved_state=json.loads((snapshot/'configuration/status.json').read_text())
    retain_image(saved_state['app_image'])
    if shutil.disk_usage(target.parent).free<receipt['uploads_bytes']+receipt['database_bytes']*2+1024**3:raise ValueError('Insufficient recovery disk space')
    with socket.socket() as probe:probe.bind(('127.0.0.1',port))
    target.mkdir(mode=0o700)
    shutil.copytree(snapshot/'configuration',target,dirs_exist_ok=True)
    shutil.copytree(snapshot/'source',target/'source');(target/'source/uploads').mkdir(exist_ok=True)
    shutil.copytree(snapshot/'ui',target/'ui')
    with tarfile.open(snapshot/'uploads.tar') as tar:
        for member in tar.getmembers():
            if not (target/member.name).resolve().is_relative_to(target/'uploads') or member.issym():raise ValueError('Unsafe upload archive member')
        tar.extractall(target,filter='data')
    for path in [target/'uploads',*(target/'uploads').rglob('*')]:os.chown(path,1000,1000)
    state=json.loads((target/'status.json').read_text());state.update(slug=slug,port=port,private_url='https://127.0.0.1:'+str(port),status='restoring',recovered_from=str(snapshot))
    (target/'status.json').write_text(json.dumps(state,indent=2))
    for name in ('.env','app.env'):
        values=dict(line.split('=',1) for line in (target/name).read_text().splitlines() if '=' in line)
        values['PUBLIC_URL']=state['private_url']
        if name=='.env':values['APP_PORT']=str(port)
        else:values['SUPABASE_PUBLIC_URL']=state['private_url']
        (target/name).write_text('\n'.join(k+'='+v for k,v in values.items())+'\n');(target/name).chmod(0o600)
    (target/'compose.json').write_text(json.dumps(service_stack(state['app_image'],target/'source',target/'ui'),indent=2))
    compose=['docker','compose','-p',slug,'-f',str(target/'compose.json')]
    try:
        run('Start recovery DB',compose+['up','-d','--wait','postgres'],cwd=target)
        roles=(snapshot/'roles.sql').read_text()
        roles=re.sub(r'^CREATE ROLE bootstrap;\s*$','',roles,flags=re.M)
        run('Restore private roles',compose+['exec','-T','postgres','psql','-U','bootstrap','-d','postgres','-v','ON_ERROR_STOP=1'],cwd=target,input=roles)
        with (snapshot/'database.dump').open('rb') as stream:
            result=subprocess.run(compose+['exec','-T','postgres','pg_restore','-U','bootstrap','-d','postgres','--clean','--if-exists','--create','--exit-on-error'],cwd=target,stdin=stream,capture_output=True,timeout=1800)
        if result.returncode:
            diagnostic=target/'restore-diagnostic.txt';diagnostic.write_bytes(result.stderr);diagnostic.chmod(0o600)
            raise RuntimeError('Database restore failed; recovered instance was not started')
        run('Start recovered private company',compose+['up','-d','--wait'],cwd=target,timeout=360)
        state['status']='ready_private_acceptance';state['recovery_verified_http']=False
        (target/'status.json').write_text(json.dumps(state,indent=2))
    except Exception:
        state['status']='recovery_failed';(target/'status.json').write_text(json.dumps(state,indent=2));raise
    return {'organization_id':state['organization_id'],'private_url':state['private_url'],'restored':True,'http_acceptance_still_required':True}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='mode',required=True)
    first=sub.add_parser('backup');first.add_argument('instance',type=Path);first.add_argument('destination',type=Path)
    second=sub.add_parser('recover');second.add_argument('snapshot',type=Path);second.add_argument('target',type=Path);second.add_argument('--port',type=int,required=True)
    args=parser.parse_args()
    try:
        result=backup(args.instance,args.destination) if args.mode=='backup' else recover(args.snapshot,args.target,args.port)
        print(json.dumps({k:v for k,v in result.items() if k!='files'}))
    except Exception as exc:
        print(json.dumps({'ok':False,'error_type':type(exc).__name__,'message':str(exc) if isinstance(exc,(ValueError,RuntimeError)) else 'Inspect protected recovery state'}));raise SystemExit(1) from None
