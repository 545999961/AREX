"""A process-shared pool of question slots, automatically released on process exit."""
import asyncio
from contextlib import asynccontextmanager
import fcntl
import os
from pathlib import Path

@asynccontextmanager
async def question_slot():
    directory = os.environ.get("LABBENCH_POOL_DIR")
    if not directory:
        yield
        return
    size = int(os.environ["LABBENCH_POOL_SIZE"])
    if size < 1:
        raise ValueError("LABBENCH_POOL_SIZE must be positive")
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    held = None
    try:
        while held is None:
            for index in range(size):
                stream = (root / f"{index}.lock").open("a")
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    stream.close()
                else:
                    held = stream
                    break
            if held is None:
                await asyncio.sleep(0.05)
        yield
    finally:
        if held is not None:
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()
