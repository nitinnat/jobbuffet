import os

import llm
import store

# exit codes that ask the shell to start the server again, in the demo or on the user's own data; Windows has no exec
restarts = {True: 85, False: 86}


def watch(httpd):
    """The shell holds this process's stdin open, so it closes when the app quits and also when the app crashes."""
    while os.read(0, 1024):
        pass
    print('[desktop] the app closed, stopping')
    llm.stop()
    httpd.shutdown()


def leave(code=0):
    """Ends the process without waiting for a scan in flight, but never in the middle of a write."""
    llm.stop()
    with store.lock:
        os._exit(code)
