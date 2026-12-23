import os
from pathlib import Path
from time import sleep

backend = Path(__file__).resolve().parent
code = backend.parent
defaults = code / 'defaults'
# set by the desktop app (desktop/main.js), which runs this server without Docker
desktop = 'DESKTOP' in os.environ


def config(name):
    """User data lives in the working directory (DATA_DIR); a shipped file there overrides the one in defaults/."""
    own = Path(name)
    return own if own.exists() else defaults / name


def replace(temp, path):
    """Windows refuses to replace a file while another thread reads it, so there it tries again until the read ends."""
    for _ in range(100 if os.name == 'nt' else 0):
        try:
            return temp.replace(path)
        except PermissionError:
            sleep(0.02)
    temp.replace(path)
