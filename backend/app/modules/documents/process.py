"""Run untrusted document decoding outside the API and queue processes."""

import os
import signal
import subprocess
import sys
from pathlib import Path


class ProcessingError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def start(*args: object, module: str = "app.modules.documents.decode") -> subprocess.Popen:
    # Decoders and OCR receive no DB URL, JWT secret or commercial configuration.
    environment = {
        key: os.environ[key]
        for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "TESSDATA_PREFIX")
        if key in os.environ
    }
    environment.update(PYTHONUTF8="1", OMP_THREAD_LIMIT="1", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.Popen(
        [sys.executable, "-m", module, *map(str, args)],
        cwd=Path(__file__).resolve().parents[3],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=os.name == "posix",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def stop(process: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    elif process.poll() is None:
        process.kill()
    process.wait(timeout=5)
