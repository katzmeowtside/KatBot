# services/permissions/access.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Iterable

import discord

# =========================================================
# ROLE IDS (EXACTLY AS PROVIDED)
# =========================================================

ROLE_ALLOWED = 1454297783539470490
ROLE_SPARECHANGE = 1458476252422734072

ROLE_GLITCH = 1454298899312283668
ROLE_PROMPTER = 1454298967381905441
ROLE_RENDERER = 1454298113744572620
ROLE_OVERDRIVE = 1458216145336139963

ROLE_WITCH = 1454298259425198152
ROLE_SCRAPYARD = 1458268396419551263
ROLE_PULLSTRINGS = 1458268488299974854
ROLE_CHAOSMODE = 1458268560727081073
ROLE_AWAKE = 1454298685268557958

try:
    from config.settings import CREATOR_ID
except Exception:
    CREATOR_ID = None


# =========================================================
# RULES (CENTRAL KNOBS)
# =========================================================

@dataclass(frozen=True)
class Rules:
    FREE_ART_DAILY_CAP: int = 5

    MID_EDIT_FREE_LIMIT: int = 5      # levels 4–6
    HIGH_EDIT_FREE_LIMIT: int = 1     # levels 7–10

    FREE_PROMPT_ELEMENTS_MAX: int = 5
    PAID_PROMPT_ELEMENTS_MAX: int = 10

    FREE_BATCH_MAX: int = 1
    SCRAPYARD_BATCH_MAX: int = 5

    INFINITE_DAILY_CAP: int = 9999


RULES = Rules()


# =========================================================
# INTERNAL HELPERS
# =========================================================

def _role_ids(member: Optional[discord.Member]) -> set[int]:
    if not member:
        return set()
    try:
        return {r.id for r in member.roles}
    except Exception:
        return set()


def has_role(member: Optional[discord.Member], role_id: int) -> bool:
    return role_id in _role_ids(member)


def has_any_role(member: Optional[discord.Member], role_ids: Iterable[int]) -> bool:
    ids = _role_ids(member)
    return any(rid in ids for rid in role_ids)


# =========================================================
# CREATOR / PAID
# =========================================================

def is_creator(member: Optional[discord.abc.User]) -> bool:
    if CREATOR_ID is None or member is None:
        return False
    return int(member.id) == int(CREATOR_ID)


def is_awake(member: Optional[discord.Member]) -> bool:
    return has_role(member, ROLE_AWAKE)


def is_paid(member: Optional[discord.Member]) -> bool:
    if is_creator(member):
        return True
    return has_any_role(
        member,
        [
            ROLE_SPARECHANGE,
            ROLE_GLITCH,
            ROLE_PROMPTER,
            ROLE_RENDERER,
            ROLE_OVERDRIVE,
            ROLE_WITCH,
            ROLE_SCRAPYARD,
            ROLE_PULLSTRINGS,
            ROLE_CHAOSMODE,
            ROLE_AWAKE,
        ],
    )


# =========================================================
# ART CAPS (SUM-BASED, WITH COMPROMISE)
# =========================================================

_ROLE_DAILY_CAP_BONUS = {
    ROLE_RENDERER: 7,
    ROLE_GLITCH: 15,
    ROLE_OVERDRIVE: 10,
}

def daily_art_cap(member: Optional[discord.Member]) -> int:
    if is_creator(member) or is_awake(member):
        return RULES.INFINITE_DAILY_CAP

    cap = RULES.FREE_ART_DAILY_CAP
    ids = _role_ids(member)

    for rid in ids:
        cap += _ROLE_DAILY_CAP_BONUS.get(rid, 0)

    # renderer + glitch compromise
    if ROLE_RENDERER in ids and ROLE_GLITCH in ids:
        cap = 20

    return cap


# =========================================================
# EDIT LEVEL ENTITLEMENTS
# =========================================================

def can_unlock_mid_edits_after_free(member: Optional[discord.Member]) -> bool:
    if is_creator(member) or is_awake(member):
        return True
    return has_any_role(member, [ROLE_GLITCH, ROLE_RENDERER, ROLE_OVERDRIVE])


def can_unlock_high_edits_after_free(member: Optional[discord.Member]) -> bool:
    if is_creator(member) or is_awake(member):
        return True
    return has_role(member, ROLE_OVERDRIVE)


# =========================================================
# PROMPT COMPLEXITY
# =========================================================

def prompt_elements_limit(member: Optional[discord.Member]) -> int:
    if is_creator(member) or is_awake(member):
        return RULES.PAID_PROMPT_ELEMENTS_MAX
    if has_role(member, ROLE_PROMPTER):
        return RULES.PAID_PROMPT_ELEMENTS_MAX
    return RULES.FREE_PROMPT_ELEMENTS_MAX


# =========================================================
# SCRAPYARD FEATURES
# =========================================================

def batch_generation_limit(member: Optional[discord.Member]) -> int:
    if is_creator(member) or is_awake(member):
        return RULES.SCRAPYARD_BATCH_MAX
    if has_role(member, ROLE_SCRAPYARD):
        return RULES.SCRAPYARD_BATCH_MAX
    return RULES.FREE_BATCH_MAX


def has_creative_tools(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_SCRAPYARD)


# =========================================================
# PULLSTRINGS FEATURES
# =========================================================

def has_memory_controls(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_PULLSTRINGS)


def has_conversation_controls(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_PULLSTRINGS)


def has_tone_steering(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_PULLSTRINGS)


def has_personality_steering(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_PULLSTRINGS)


# =========================================================
# WITCHCRAFT (HARD-LIMITED)
# =========================================================

def has_witchcraft(member: Optional[discord.Member]) -> bool:
    if is_creator(member) or is_awake(member):
        return True
    return has_any_role(member, [ROLE_WITCH, ROLE_PULLSTRINGS])


# =========================================================
# CHAOSMODE
# =========================================================

def has_experimental_features(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_CHAOSMODE)


def do_not_complain_mode(member: Optional[discord.Member]) -> bool:
    return is_creator(member) or is_awake(member) or has_role(member, ROLE_CHAOSMODE)

