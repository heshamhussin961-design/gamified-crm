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
    if '<title>الصائب CRM</title>' not in index:
        raise ValueError('Wrong company UI')
    if not (source / 'logo.png').is_file():
        raise ValueError('Company logo is missing')
    destination.mkdir(parents=True, exist_ok=True)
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
    temporary = destination / 'index.next.html'
    temporary.write_bytes((source / 'index.html').read_bytes())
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
            os.replace(temporary, old_index)
        raise
    receipt = {'commit': revision, 'index_sha256': hashlib.sha256(index.encode()).hexdigest()}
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
