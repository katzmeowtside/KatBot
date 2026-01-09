import json
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Tuple


class UsageStore:
    """
    Simple JSON-backed usage store for:
    - daily generation count (UTC day bucket)
    - edit usage buckets (mid/high)
    """

    def __init__(self, usage_file: Path):
        self.usage_file = usage_file
        self.lock = asyncio.Lock()

    def _load(self) -> dict:
        if not self.usage_file.exists():
            return {"users": {}}
        try:
            return json.loads(self.usage_file.read_text(encoding="utf-8"))
        except Exception:
            return {"users": {}}

    def _save(self, data: dict) -> None:
        self.usage_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _today_utc(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    async def get_edit_counts(self, user_id: int) -> Tuple[int, int]:
        """Returns (mid_uses_4_6, high_uses_7_10)"""
        async with self.lock:
            data = self._load()
            u = data.setdefault("users", {}).setdefault(str(user_id), {})
            mid = int(u.get("mid_uses_4_6", 0))
            high = int(u.get("high_uses_7_10", 0))
            return mid, high

    async def inc_edit_count(self, user_id: int, bucket: str) -> int:
        """
        bucket: "mid_uses_4_6" or "high_uses_7_10"
        """
        async with self.lock:
            data = self._load()
            u = data.setdefault("users", {}).setdefault(str(user_id), {})
            u[bucket] = int(u.get(bucket, 0)) + 1
            self._save(data)
            return int(u[bucket])

    async def get_gen_count_today(self, user_id: int) -> int:
        async with self.lock:
            data = self._load()
            u = data.setdefault("users", {}).setdefault(str(user_id), {})
            day = self._today_utc()

            daily = u.setdefault("gen_daily", {})
            if daily.get("date") != day:
                daily["date"] = day
                daily["count"] = 0
                u["gen_daily"] = daily
                self._save(data)

            return int(daily.get("count", 0))

    async def inc_gen_count_today(self, user_id: int) -> int:
        async with self.lock:
            data = self._load()
            u = data.setdefault("users", {}).setdefault(str(user_id), {})
            day = self._today_utc()

            daily = u.setdefault("gen_daily", {})
            if daily.get("date") != day:
                daily["date"] = day
                daily["count"] = 0

            daily["count"] = int(daily.get("count", 0)) + 1
            u["gen_daily"] = daily
            self._save(data)
            return int(daily["count"])

