"""Dedicated server Chromium. Owner logs in here; desktop profiles are never imported."""
import os,pathlib,signal,subprocess,time
from playwright.sync_api import sync_playwright

ROOT=pathlib.Path('/srv/saeb-browser')
children=[]


def child(args):
    process=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    children.append(process)
    return process


def main():
    assert os.getuid()!=0,'Browser must run as its dedicated non-root user'
    os.umask(0o077)
    signal.signal(signal.SIGTERM,lambda *_:(_ for _ in ()).throw(KeyboardInterrupt()))
    child(['Xvfb',':95','-screen','0','1600x1000x24','-nolisten','tcp','-ac'])
    time.sleep(2)
    child(['fluxbox','-display',':95'])
    try:
        with sync_playwright() as pw:
            context=pw.chromium.launch_persistent_context(str(ROOT/'data/profile'),headless=False,
                chromium_sandbox=True,viewport=None,accept_downloads=True,
                args=['--remote-debugging-address=127.0.0.1','--remote-debugging-port=9223','--window-size=1600,1000'])
            # Keep startup light. Collectors open the other sources only when due.
            targets=['https://find.reelly.io/projects/2390']
            for target in targets:
                if not any(target.split('/')[2] in p.url for p in context.pages):
                    page=context.new_page()
                    try:page.goto(target,wait_until='domcontentloaded',timeout=60000)
                    except Exception as exc:
                        print('Initial source navigation requires review: '+type(exc).__name__,flush=True)
            reelly=next((p for p in context.pages if 'find.reelly.io' in p.url),None)
            if reelly:reelly.bring_to_front()
            # Onboarding viewer is loopback-only and expires. Collection does not
            # depend on this viewer, the SSH tunnel, or the owner's computer.
            vnc=child(['x11vnc','-display',':95','-localhost','-rfbport','5901','-forever','-shared','-nopw','-quiet'])
            viewer=child(['websockify','--web=/usr/share/novnc','127.0.0.1:6081','127.0.0.1:5901'])
            expires=time.monotonic()+3600
            while True:
                context.pages[0].wait_for_timeout(1000)
                if time.monotonic()>expires:
                    for process in (viewer,vnc):
                        if process.poll() is None:process.terminate()
    finally:
        for process in reversed(children):
            if process.poll() is None:process.terminate()


if __name__=='__main__':main()
