"""The lane hold for a site PC update (design 2026-12-16, "spbe-gate"): while on, an idle lane takes
no new vehicle; a lane mid-visit finishes. It ends by itself at its deadline, so an updater that
crashed never locks the gate. Kept in a file: the edge restarted by the swap comes up still held."""

import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

TTL_S = 1200  # 20 min; the updater refreshes it every 60 s while it waits and installs
TTL_MAX_S = 3600

log = logging.getLogger(__name__)


@dataclass
class Hold:
    until: datetime | None = None
    path: Path | None = None  # None: not kept (tests)

    @classmethod
    def load(cls, path: Path) -> "Hold":
        """The hold the edge had before a restart; a missing or broken file is no hold."""
        try:
            until = datetime.fromisoformat(json.loads(path.read_text())["sampai"])
        except (OSError, ValueError, KeyError, TypeError):
            until = None
        if until is not None and until.tzinfo is None:
            until = None
        return cls(until=until, path=path)

    def set(self, on: bool, ttl_s: int, now: datetime) -> None:
        self.until = now + timedelta(seconds=ttl_s) if on else None
        if self.path is not None:
            self._keep(self.path)

    def _keep(self, path: Path) -> None:
        try:
            if self.until is None:
                path.unlink(missing_ok=True)
                return
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(json.dumps({"sampai": self.until.isoformat()}))
            os.replace(tmp, path)
        except OSError as e:  # the hold still works in memory; only a restart would drop it
            log.error("update hold not kept in %s: %s", path, e)

    def on(self, now: datetime) -> bool:
        return self.until is not None and now < self.until
