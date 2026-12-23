from pathlib import Path

backend = Path(__file__).resolve().parent
code = backend.parent
defaults = code / 'defaults'


def config(name):
    """User data lives in the working directory (DATA_DIR); a shipped file there overrides the one in defaults/."""
    own = Path(name)
    return own if own.exists() else defaults / name
