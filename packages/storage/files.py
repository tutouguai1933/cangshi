from __future__ import annotations

from datetime import datetime
from pathlib import Path


class FileStorage:
    def __init__(self, config):
        self._config = config

    def save_text(self, subdir: str, filename: str, content: str) -> Path:
        target_dir = self._config.raw_dir / subdir
        target_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        safe_name = filename.replace(" ", "_")
        target_path = target_dir / f"{timestamp}_{safe_name}"
        target_path.write_text(content, encoding="utf-8")
        return target_path
