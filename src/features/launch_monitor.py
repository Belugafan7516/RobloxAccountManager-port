import threading

# one launch at a time across batch, auto-rejoin and websocket
LAUNCH_LOCK = threading.Lock()
