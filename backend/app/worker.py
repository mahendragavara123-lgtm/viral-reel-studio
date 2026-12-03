"""RQ worker entrypoint: `python -m app.worker`."""
import logging
import shutil

from rq import Worker

from .config import get_settings
from .jobs import QUEUE, recover_interrupted, requeue_orphans
from .ratelimit import get_redis

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("vrs.worker")


def main() -> None:
    s = get_settings()
    n = recover_interrupted()
    if n:
        log.warning("marked %d interrupted job(s) as failed (retryable)", n)
    q = requeue_orphans()
    if q:
        log.warning("re-queued %d job(s) whose queue entry was lost", q)
    # remove orphaned work dirs from crashed runs (keep the synth cache)
    for d in s.work_dir.iterdir():
        if d.is_dir() and d.name != "_cache":
            shutil.rmtree(d, ignore_errors=True)
    # NOTE: do not load Whisper here. RQ forks a child process per job and CTranslate2's thread pool
    # deadlocks after fork(); each job loads the model itself (about a second from the local cache).
    log.info("whisper model: %s", s.whisper_model)
    Worker([QUEUE], connection=get_redis()).work(with_scheduler=False)


if __name__ == "__main__":
    main()
