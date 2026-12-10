import json
import logging
import os
import signal
import subprocess
from pathlib import Path
from threading import Event
from time import monotonic
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_engine
from app.modules.documents import queue
from app.modules.documents.availability import record_heartbeat
from app.modules.documents.decode import ERRORS
from app.modules.documents.process import ProcessingError, start, stop
from app.modules.documents.schemas import Extraction
from app.modules.documents.storage import MEDIA, attempt_directory, original

logger = logging.getLogger(__name__)
HEARTBEAT = Path("/tmp/stockpilot-documents-heartbeat") if os.name == "posix" else None
KINDS = {value: key for key, value in MEDIA.items()}
WORKER_ID = uuid4()


def heartbeat() -> None:
    if HEARTBEAT:
        HEARTBEAT.touch()


def run_once(shutdown: Event) -> bool:
    settings = get_settings()
    with Session(get_engine()) as session:
        record_heartbeat(session, WORKER_ID)
        session.commit()
        job = queue.claim(session)
    heartbeat()
    if job is None:
        return False
    process = None
    try:
        directory = attempt_directory(job.document_id, job.attempt_id).resolve()
        directory.mkdir(mode=0o700)
        deadline = monotonic() + settings.document_timeout_seconds
        process = start(
            "process", original(job.document_id).resolve(), KINDS[job.media_type], directory,
            settings.document_max_pages, settings.document_max_pixels, job.digest,
            settings.document_tesseract, settings.document_ocr_timeout_seconds,
        )
        last_progress = 0
        next_report = monotonic() + 4
        while process.poll() is None:
            if shutdown.wait(0.25):
                raise ProcessingError("INTERRUPTED")
            if monotonic() >= deadline:
                raise ProcessingError("TIMEOUT")
            heartbeat()
            if monotonic() >= next_report:
                with Session(get_engine()) as session, session.begin():
                    record_heartbeat(session, WORKER_ID)
                next_report = monotonic() + 4
            marker = directory / "progress.json"
            if marker.is_file():
                pages_done = int(marker.read_text(encoding="ascii"))
                if pages_done > last_progress:
                    with Session(get_engine()) as session:
                        if not queue.progress(session, job, pages_done):
                            return True  # The claim expired or another worker owns it.
                    last_progress = pages_done
        if monotonic() >= deadline:
            raise ProcessingError("TIMEOUT")
        if process.returncode:
            path = directory / "error.json"
            code = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else "PROCESS_FAILED"
            raise ProcessingError(code if code in ERRORS else "PROCESS_FAILED")
        extraction = Extraction.model_validate_json((directory / "result.json").read_bytes())
        with Session(get_engine()) as session:
            if queue.finish(session, job, extraction=extraction):
                logger.info("document_processed id=%s attempt=%s pages=%s", job.document_id, job.attempt_id, job.page_count)
    except SQLAlchemyError:
        # A transient DB failure leaves an expiring lease. Never overwrite a newer claim.
        raise
    except Exception as error:
        if process is not None and process.poll() is None:
            stop(process)
        code = error.code if isinstance(error, ProcessingError) else "PROCESS_FAILED"
        logger.warning("document_processing_error id=%s attempt=%s code=%s type=%s", job.document_id, job.attempt_id, code, type(error).__name__)
        with Session(get_engine()) as session:
            queue.finish(session, job, error=code)
    finally:
        if process is not None and process.poll() is None:
            stop(process)
    return True


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.documents_mode != "enabled":
        logger.info("document_worker_disabled")
        return
    result = subprocess.run([settings.document_tesseract, "--list-langs"], capture_output=True, text=True, timeout=10, check=True)
    if not {"fra", "ara", "osd"}.issubset(result.stdout.splitlines()):
        raise RuntimeError("Tesseract doit disposer des modèles fra, ara et osd.")
    shutdown = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: shutdown.set())
    try:
        while not shutdown.is_set():
            try:
                if not run_once(shutdown):
                    shutdown.wait(1)
            except SQLAlchemyError as error:
                logger.warning("document_queue_unavailable type=%s", type(error).__name__)
                shutdown.wait(3)
    finally:
        if get_engine.cache_info().currsize:
            get_engine().dispose()


if __name__ == "__main__":
    main()
