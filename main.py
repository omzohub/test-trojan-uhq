# main.py
import threading
import payload
import gui

threading.Thread(target=payload.run, daemon=False).start()
gui.run()