"""Read PDFs in a separate process, so that a damaged file cannot take the program down.

PDF pages are drawn by native code. A few real files make it crash or run without end, and neither can
be caught from inside the same process. A fresh process costs a fraction of a second per call.
"""

import os
import pickle
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

SECONDS = float(os.environ.get("OPSLEDGER_READ_SECONDS", "180"))


class Failed(Exception):
    """The reading process crashed or took too long."""


def run(work: Callable[..., Any], *args: Any) -> Any:
    """work(*args) in a reading process. Raises Failed if that process crashes or hangs."""
    package = str(Path(__file__).parent.parent)
    found = os.environ.get("PYTHONPATH")
    environment = os.environ | {"PYTHONPATH": os.pathsep.join(filter(None, [package, found]))}
    command = [sys.executable, "-m", "opsledger.isolate"]
    try:
        done = subprocess.run(
            command, input=pickle.dumps((work, args)), capture_output=True, timeout=SECONDS,
            env=environment,
        )
    except subprocess.TimeoutExpired as error:
        raise Failed(f"it took longer than {SECONDS:.0f} seconds") from error
    if done.returncode or not done.stdout:
        raise Failed("it crashed the PDF reader")
    ok, value = pickle.loads(done.stdout)
    if not ok:
        raise value
    return value


def _serve() -> None:
    # The answer goes out on the real standard output; anything else printed goes to standard error.
    answers = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    work, args = pickle.load(sys.stdin.buffer)
    try:
        reply = (True, work(*args))
    except Exception as error:  # handed back to whoever asked
        reply = (False, error)
    pickle.dump(reply, answers)
    answers.close()


if __name__ == "__main__":
    _serve()
