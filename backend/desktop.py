import os
from threading import Timer

import llm
import store

# exit codes that ask the shell to start the server again, in the demo or on the user's own data; Windows has no exec
restarts = {True: 85, False: 86}
# how long a stop waits for the requests in flight, which a scan can starve on a slow computer; the shell kills after 10
patience = 5


def watch(httpd):
    """The shell holds this process's stdin open, so it closes when the app quits and also when the app crashes."""
    while os.read(0, 1024):
        pass
    print('[desktop] the app closed, stopping')
    llm.stop()
    late = Timer(patience, leave)
    late.daemon = True
    late.start()
    httpd.shutdown()


def leave(code=0):
    """Ends the process without waiting for a scan in flight, but never in the middle of a write."""
    llm.stop()
    with store.lock:
        os._exit(code)
