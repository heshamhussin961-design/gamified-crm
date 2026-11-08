"""Recover unused build cache before the existing release space guard.

Never removes images, containers, volumes, project assets or backups.
"""
import shutil
import subprocess
import sys


def ensure(path,minimum=8*1024**3,usage=shutil.disk_usage,run=subprocess.run):
    free=usage(path).free
    if free<=minimum:
        print('Freeing unused build cache before release',flush=True)
        run(['docker','builder','prune','-f'],check=True,stdout=subprocess.DEVNULL)
        free=usage(path).free
    if free<=minimum:
        raise RuntimeError('Release stopped: insufficient build space after cache cleanup; application and data retained')
    return free


if __name__=='__main__':
    print('Available build bytes:',ensure(sys.argv[1]))
