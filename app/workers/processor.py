"""Background file processor: extract -> chunk -> embed -> index.

Runs as a separate loop against the `jobs` table so that:
  * uploads return immediately (HTTP 202) instead of blocking on a large PDF;
  * status survives a restart (a crashed 'running' job is reclaimed);
  * failures are recorded per-file and surfaced in the UI (§2.1).
"""
from __future__ import annotations

from typing import Optional

import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from ..db.models import Chunk, File, Job, Section
from ..db.session import SessionLocal
from ..services.chunk import chunk_text
from ..services.embed import embed_passages

log = logging.getLogger("kc.worker")

STALE_AFTER = timedelta(minutes=10)
MAX_ATTEMPTS = 3


def enqueue(db, user_id: str, file_id: str) -> Job:
    job = Job(user_id=user_id, file_id=file_id, state="pending")
    db.add(job)
    return job


def _claim(db) -> Optional[Job]:
    """Atomically claim one job. SKIP LOCKED lets multiple workers coexist."""
    row = db.execute(
        select(Job)
        .where(Job.state == "pending")
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    ).scalars().first()
    if row is None:
        return None
    row.state = "running"
    row.locked_at = datetime.now(timezone.utc)
    row.attempts += 1
    db.commit()
    return row


def _reclaim_stale(db) -> int:
    """Return jobs orphaned by a crash to the pending pool."""
    cutoff = datetime.now(timezone.utc) - STALE_AFTER
    result = db.execute(
        update(Job)
        .where(Job.state == "running", Job.locked_at < cutoff, Job.attempts < MAX_ATTEMPTS)
        .values(state="pending", locked_at=None)
    )
    db.commit()
    return int(result.rowcount or 0)


def process_file(db, file: File) -> dict:
    """Idempotent: re-processing a file replaces its chunks."""
    section = db.get(Section, file.section_id)
    if section is None:
        raise RuntimeError("Section no longer exists")

    file.status = "processing"
    db.commit()

    # Instruction sections are stored whole — no chunking, no embeddings (§2.1).
    if section.type == "instruction":
        db.execute(Chunk.__table__.delete().where(Chunk.__table__.c.file_id == file.id))
        file.chunk_count = 0
        file.status = "ready"
        file.error_message = None
        db.commit()
        return {"mode": "instruction", "chunks": 0}

    text = file.raw_text or ""
    if not text.strip():
        raise RuntimeError("No text to index")

    pieces = chunk_text(text)
    if not pieces:
        raise RuntimeError("Chunking produced no output")

    vectors = embed_passages([p["text"] for p in pieces])
    if len(vectors) != len(pieces):
        raise RuntimeError("Embedding count mismatch")

    # Replace old chunks so re-processing never duplicates content.
    db.execute(Chunk.__table__.delete().where(Chunk.__table__.c.file_id == file.id))
    db.add_all([
        Chunk(
            user_id=file.user_id, section_id=file.section_id, file_id=file.id,
            ordinal=piece["ordinal"], text=piece["text"],
            token_count=piece["token_count"], embedding=vector,
        )
        for piece, vector in zip(pieces, vectors)
    ])

    file.chunk_count = len(pieces)
    file.status = "ready"
    file.error_message = None
    db.commit()
    return {"mode": "memory", "chunks": len(pieces)}


def run_once(db) -> bool:
    job = _claim(db)
    if job is None:
        return False

    file = db.get(File, job.file_id)
    if file is None:                       # deleted while queued
        job.state = "done"
        db.commit()
        return True

    try:
        info = process_file(db, file)
        job.state = "done"
        job.last_error = None
        db.commit()
        log.info("processed %s (%s)", file.filename, info)
    except Exception as exc:               # noqa: BLE001 - must not kill the loop
        db.rollback()
        message = f"{type(exc).__name__}: {exc}"[:2000]
        file = db.get(File, job.file_id)
        if file is not None:
            file.status = "error"
            file.error_message = message
        job.last_error = message
        job.state = "pending" if job.attempts < MAX_ATTEMPTS else "failed"
        db.commit()
        log.warning("job %s failed (attempt %s): %s", job.id, job.attempts, message)
    return True


def main(poll_interval: float = 1.0) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    log.info("worker started")
    last_reclaim = 0.0
    while True:
        db = SessionLocal()
        try:
            if time.time() - last_reclaim > 60:
                _reclaim_stale(db)
                last_reclaim = time.time()
            worked = run_once(db)
        except Exception as exc:           # noqa: BLE001
            log.error("worker loop error: %s", exc)
            worked = False
        finally:
            db.close()
        if not worked:
            time.sleep(poll_interval)


if __name__ == "__main__":
    main()
