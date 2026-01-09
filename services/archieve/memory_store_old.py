from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Any


def _safe_load_json(path: Path) -> Dict[str, Any]:
    try:
        if not path.exists():
            return {}
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _safe_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


@dataclass
class MemoryStoreConfig:
    """
    Where memory lives on disk.
    Defaults are sane and match your existing "data/" convention.
    """
    user_memory_path: Path = Path("data/ai/user_memory.json")
    server_protocol_path: Path = Path("data/ai/server_protocols.json")

    # Limits to keep memory from turning into a novel
    max_user_lines: int = 50
    max_server_lines: int = 50


class MemoryStore:
    """
    Persistent store for:
    - per-user memory lines
    - per-guild server protocol lines

    Data format on disk:
    user_memory.json:
      { "<user_id>": ["line1", "line2", ...] }

    server_protocols.json:
      { "<guild_id>": ["rule1", "rule2", ...] }
    """

    def __init__(self, cfg: Optional[MemoryStoreConfig] = None):
        self.cfg = cfg or MemoryStoreConfig()

    # =========================================================
    # USER MEMORY
    # =========================================================

    def get_user_memory_lines(self, user_id: int) -> List[str]:
        data = _safe_load_json(self.cfg.user_memory_path)
        lines = data.get(str(user_id), [])
        if not isinstance(lines, list):
            return []
        return [str(x).strip() for x in lines if str(x).strip()][: self.cfg.max_user_lines]

    def add_user_memory_line(self, user_id: int, line: str) -> None:
        line = (line or "").strip()
        if not line:
            return

        data = _safe_load_json(self.cfg.user_memory_path)
        key = str(user_id)
        lines = data.get(key, [])

        if not isinstance(lines, list):
            lines = []

        # de-dupe exact matches
        if line in lines:
            return

        lines.append(line)
        lines = lines[-self.cfg.max_user_lines :]
        data[key] = lines
        _safe_write_json(self.cfg.user_memory_path, data)

    def set_user_memory_lines(self, user_id: int, lines: List[str]) -> None:
        clean = [str(x).strip() for x in (lines or []) if str(x).strip()]
        clean = clean[-self.cfg.max_user_lines :]

        data = _safe_load_json(self.cfg.user_memory_path)
        data[str(user_id)] = clean
        _safe_write_json(self.cfg.user_memory_path, data)

    def clear_user_memory(self, user_id: int) -> None:
        data = _safe_load_json(self.cfg.user_memory_path)
        key = str(user_id)
        if key in data:
            del data[key]
            _safe_write_json(self.cfg.user_memory_path, data)

    # =========================================================
    # SERVER PROTOCOLS
    # =========================================================

    def get_server_protocol_lines(self, guild_id: int) -> List[str]:
        data = _safe_load_json(self.cfg.server_protocol_path)
        lines = data.get(str(guild_id), [])
        if not isinstance(lines, list):
            return []
        return [str(x).strip() for x in lines if str(x).strip()][: self.cfg.max_server_lines]

    def add_server_protocol_line(self, guild_id: int, line: str) -> None:
        line = (line or "").strip()
        if not line:
            return

        data = _safe_load_json(self.cfg.server_protocol_path)
        key = str(guild_id)
        lines = data.get(key, [])

        if not isinstance(lines, list):
            lines = []

        if line in lines:
            return

        lines.append(line)
        lines = lines[-self.cfg.max_server_lines :]
        data[key] = lines
        _safe_write_json(self.cfg.server_protocol_path, data)

    def set_server_protocol_lines(self, guild_id: int, lines: List[str]) -> None:
        clean = [str(x).strip() for x in (lines or []) if str(x).strip()]
        clean = clean[-self.cfg.max_server_lines :]

        data = _safe_load_json(self.cfg.server_protocol_path)
        data[str(guild_id)] = clean
        _safe_write_json(self.cfg.server_protocol_path, data)

    def clear_server_protocols(self, guild_id: int) -> None:
        data = _safe_load_json(self.cfg.server_protocol_path)
        key = str(guild_id)
        if key in data:
            del data[key]
            _safe_write_json(self.cfg.server_protocol_path, data)

