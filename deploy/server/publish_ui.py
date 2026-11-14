"""Publish a complete UI after validation, retaining old hashed assets for open tabs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
import urllib.request
from urllib.parse import urljoin


def validate_identity(source,index,assets,public_url):
    if '<title>الصائب CRM</title>' in index:
        if not (source/'logo.png').is_file():raise ValueError('Company logo is missing')
        return 'legacy-company'
    manifest_path=source/'company-ui.json'
    if '<title>CRM</title>' not in index or '/api/company/brand-logo' not in index or not manifest_path.is_file():
        raise ValueError('Wrong company UI or missing runtime identity manifest')
    manifest=json.loads(manifest_path.read_text())
    if manifest.get('format')!='runtime-company-branding-v1' or manifest.get('index_sha256')!=hashlib.sha256(index.encode()).hexdigest():
        raise ValueError('Runtime identity entry checksum failed')
    expected=manifest.get('assets')
    actual={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in (source/'assets').rglob('*') if p.is_file()}
    if not actual or expected!=actual or any(a.removeprefix('/app/') not in actual for a in assets):
        raise ValueError('Runtime UI assets do not match the identity manifest')
    javascript=''.join((source/name).read_text(encoding='utf-8') for name in actual if name.endswith('.js'))
    if any(field not in javascript for field in ('/api/config','company_name','coordinator_name')):
        raise ValueError('Runtime company identity bootstrap is missing')
    if public_url:
        with urllib.request.urlopen(urljoin(public_url,'/api/config'),timeout=30) as response:
            identity=json.load(response).get('branding',{})
        if not isinstance(identity.get('company_name'),str) or not identity['company_name'].strip() or not identity.get('coordinator_name'):
            raise ValueError('Deployment company identity is unavailable')
        if identity.get('logo_url') not in (None,'/api/company/brand-logo'):
            raise ValueError('Deployment logo does not use the company identity endpoint')
    return 'runtime-company-branding-v1'


def publish(source, destination, revision, public_url=None):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not re.fullmatch(r'[a-f0-9]{40}', revision):
        raise ValueError('Expected a full commit SHA')
    index = (source / 'index.html').read_text(encoding='utf-8')
    files = list(source.rglob('*'))
    if any(p.is_symlink() for p in files):
        raise ValueError('Symlinks are not allowed in the UI release')
    assets = re.findall(r'(?:src|href)="(/app/assets/[^"]+)"', index)
    if not assets or not any(a.endswith('.js') for a in assets):
        raise ValueError('UI entry assets are missing')
    for asset in assets:
        path = (source / asset.removeprefix('/app/')).resolve()
        if source not in path.parents or not path.is_file():
            raise ValueError('UI entry references a missing asset')
    identity_mode=validate_identity(source,index,assets,public_url)
    destination.mkdir(parents=True, exist_ok=True)
    destination.chmod(0o755)
    old_index = destination / 'index.html'
    previous = old_index.read_bytes() if old_index.exists() else None
    if previous is not None:
        backup = destination / '.release-backups'
        backup.mkdir(exist_ok=True)
        (backup / f'{time.time_ns()}.html').write_bytes(previous)
    for item in source.iterdir():
        if item.name == 'index.html':
            continue
        if item.is_dir():
            shutil.copytree(item, destination / item.name, dirs_exist_ok=True)
        else:
            shutil.copy2(item, destination / item.name)
    # Private staging directories and restrictive operator umasks must not
    # make public assets unreadable by nginx. Only validated release paths
    # are normalized; unrelated private files are not traversed.
    for item in files:
        if item.relative_to(source).as_posix() == 'index.html':
            continue
        (destination / item.relative_to(source)).chmod(0o755 if item.is_dir() else 0o644)
    temporary = destination / 'index.next.html'
    temporary.write_bytes((source / 'index.html').read_bytes())
    temporary.chmod(0o644)
    os.replace(temporary, old_index)
    try:
        if public_url:
            request = urllib.request.Request(public_url, headers={'Cache-Control': 'no-cache'})
            with urllib.request.urlopen(request, timeout=30) as response:
                actual = response.read().decode('utf-8')
            actual = re.sub(r'(<meta name="csp-nonce" content=")[^"]+("\s*/>)', r'\1__CSP_NONCE__\2', actual)
            if actual != index:
                raise RuntimeError('Public UI does not match the published release')
    except Exception:
        if previous is not None:
            temporary.write_bytes(previous)
            temporary.chmod(0o644)
            os.replace(temporary, old_index)
        raise
    receipt = {'commit': revision, 'index_sha256': hashlib.sha256(index.encode()).hexdigest(),'identity_mode':identity_mode}
    (destination / 'release.json').write_text(json.dumps(receipt), encoding='utf-8')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--public-url')
    args = parser.parse_args()
    print(json.dumps(publish(args.source, args.destination, args.commit, args.public_url)))
