import concurrent.futures
import threading
import time
import json
from types import SimpleNamespace
from pathlib import Path
import offplan_image_storage as storage
import pytest


@pytest.mark.parametrize('slots',[1,2])
def test_network_pool_cannot_start_unbounded_compression(monkeypatch,slots):
    monkeypatch.setattr(storage,'_COMPRESSION_SLOTS',threading.BoundedSemaphore(slots))
    lock=threading.Lock();state={'all':0,'pdf':0,'peak':0,'pdf_peak':0}
    def compress(pdf=False):
        with lock:
            state['all']+=1;state['pdf']+=int(pdf)
            state['peak']=max(state['peak'],state['all']);state['pdf_peak']=max(state['pdf_peak'],state['pdf'])
        time.sleep(.02)
        with lock:state['all']-=1;state['pdf']-=int(pdf)
        return True
    monkeypatch.setattr(storage,'_compress_brochure',lambda file:compress(True))
    def image_process(*a,**kw):
        compress()
        return SimpleNamespace(stdout=json.dumps({'mime':'image/webp','compressed':True}))
    monkeypatch.setattr('subprocess.run',image_process)
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        jobs=[pool.submit(storage.compress_brochure,None) if i%3==0 else pool.submit(storage.compress_image,Path('fixture.png'),'image/png') for i in range(24)]
        assert all(job.result() for job in jobs)
    assert state['peak']==slots and state['pdf_peak']==1 and state['all']==0
