"""Per-installation internal workflow worker; no shared credentials or external operations."""
import logging
import os
import signal
import threading

import db_client
import company_workflow_store as store
from company_workflow_runner import run_job
from rental_access import status


def main():
    stop=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    db_client.init_clients()
    while not stop.is_set():
        try:
            store.worker_tick()
            if os.getenv('WA_INBOUND_ONLY_ACCOUNT_ID'):
                from wa_inbound_only import process_one
                process_one(os.getenv('DEFAULT_ORG_ID'))
            # Keep readiness truthful without attempting paid calls before configuration.
            if os.getenv('OPENAI_API_KEY') and status(os.getenv('DEFAULT_ORG_ID'))['active']:
                job=store.claim()
                if job:run_job(job)
        except Exception:
            logging.exception('Company worker iteration failed; no blind provider retry')
        stop.wait(10)


if __name__=='__main__':main()
