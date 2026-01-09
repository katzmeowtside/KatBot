from __future__ import annotations

import json
from pathlib import Path
from typing import List, Dict, Any

from services.ai.memory_store import MemoryStore, MemoryStoreConfig
from services.ai.prompt_builder import PromptContext, build_system_prompt
from services.permissions.access import is_paid, is_creator


class MemoryStore:
    """
    Lightweight per-user memory store.
    Stores short, stable facts/preferences extracted from [MEMORY: ...] tags.
    """

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: Dict[str, List[str]] = {}
        self._load()

    # -------------------------
    # Internal IO
    # -------------------------
    def _load(self) -> None:
        if not self.path.exists():
            self._data = {}
            return
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            # Corrupt memory should not crash the bot
            self._data = {}

    def _save(self) -> None:
        try:
            self.path.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    # -------------------------
    # Public API
    # -------------------------
    def get_user_memory(self, user_id: int) -> List[str]:
        return list(self._data.get(str(user_id), []))

    def add_user_memory(self, user_id: int, line: str) -> None:
        """
        Add a single memory line if it is not already present.
        Enforces short, clean entries.
        """
        key = str(user_id)
        clean = line.strip()

        if not clean:
            return
        if len(clean) > 120:
            return

        user_mem = self._data.setdefault(key, [])

        if clean in user_mem:
            return

        user_mem.append(clean)

        # Hard cap per user to avoid runaway lore hoarding
        if len(user_mem) > 50:
            self._data[key] = user_mem[-50:]

        self._save()

    def clear_user_memory(self, user_id: int) -> None:
        key = str(user_id)
        if key in self._data:
            del self._data[key]
            self._save()

