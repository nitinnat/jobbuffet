from functools import wraps
from threading import RLock

# one writer at a time for every JSON store, from request threads and from the scan and judge threads alike. Reads take
# no lock: every write replaces its file atomically, so a reader sees the old content or the new
lock = RLock()


def locked(function):
    @wraps(function)
    def call(*args, **options):
        with lock:
            return function(*args, **options)
    return call


def stamp(*paths):
    """Each file's identity and content state: an atomic replace changes the inode, an edit the size or mtime."""
    found = []
    for path in paths:
        try:
            info = path.stat()
            found.append((info.st_ino, info.st_mtime_ns, info.st_size))
        except FileNotFoundError:
            found.append(None)
    return tuple(found)
