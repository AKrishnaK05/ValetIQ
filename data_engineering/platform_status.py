"""Atomically publish small, payload-free status snapshots."""
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def report(component, **status):
    directory = Path(os.environ.get("STREAM_STATUS_DIR", "/status"))
    with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False, encoding="utf-8") as output:
        json.dump({"observed_at": datetime.now(timezone.utc).isoformat(), **status}, output)
    os.replace(output.name, directory / (component + ".json"))
