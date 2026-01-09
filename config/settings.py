import os
from pathlib import Path
from typing import Set

from openai import AsyncOpenAI

# Separate file that never resets unless you delete it
USAGE_FILE = Path("usage.json")

# Creator always bypasses paywall
CREATOR_ID = int(os.getenv("CREATOR_ID", "1429887737053581474"))

# Paid role IDs (comma-separated ints), example:
# KATBOT_PAID_ROLE_IDS="123,456,789"
PAID_ROLE_IDS: Set[int] = set()
_raw_role_ids = os.getenv("KATBOT_PAID_ROLE_IDS", "").strip()
if _raw_role_ids:
    for part in _raw_role_ids.split(","):
        part = part.strip()
        if part.isdigit():
            PAID_ROLE_IDS.add(int(part))

# OpenAI client for edits
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
KATBOT_IMAGE_EDIT_MODEL = os.getenv("KATBOT_IMAGE_MODEL", "gpt-image-1-mini")
openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# Prefix (for usage text only; actual prefix is configured in your bot launcher)
PREFIX = "!k"

