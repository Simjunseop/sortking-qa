"""Cooperative pause at the end of a completed random action."""
import os
import time
from pathlib import Path


def checkpoint(completed, total):
    marker = os.getenv("QA_PAUSE_FILE")
    if not marker:
        return
    print(f"\n[QA_PROGRESS] {completed}/{total}", flush=True)
    if completed >= total:
        return
    request = Path(marker)
    if request.exists():
        print("\n[QA_PAUSED]", flush=True)
        while request.exists():
            time.sleep(0.10)
        print("\n[QA_RESUMED]", flush=True)


def finish_random():
    if os.getenv("QA_PAUSE_FILE"):
        print("\n[QA_RANDOM_END]", flush=True)
