"""Exclusive advisory locks on workspace files, released when the file closes."""
from contextlib import contextmanager
import errno
import os
from time import sleep

if os.name == "nt":
    import msvcrt
else:
    import fcntl


@contextmanager
def exclusive_file_lock(path, *, blocking: bool = True):
    with path.open("ab") as lock:
        if os.name == "nt":
            # All processes lock the first byte, including on an empty lock file.
            lock.seek(0)
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                        raise
                    if not blocking:
                        yield False
                        return
                    sleep(0.05)
            try:
                yield True
            finally:
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                if blocking:
                    raise
                yield False
                return
            yield True
