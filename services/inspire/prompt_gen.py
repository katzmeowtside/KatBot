import json
import os
import random
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Set, Optional


def _sha1(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()


@dataclass
class _ShuffleBag:
    items: List[str]
    bag: List[str] = field(default_factory=list)

    def draw(self) -> str:
        if not self.bag:
            self.bag = self.items[:]
            random.shuffle(self.bag)
        return self.bag.pop()


@dataclass
class _State:
    used_hashes: Set[str] = field(default_factory=set)
    recent_prompts: List[str] = field(default_factory=list)


class InspirePromptGen:
    """
    Generates randomized inspiration prompts with tiered prompt density.

    - Free users: 3–5 elements (shorter prompts)
    - Paid users: 6–10 elements (more stacked prompts)
    """

    def __init__(self, state_path: str):
        self.state_path = state_path
        self.state = _State()
        self._load_state()

        # Pools: add/replace as you want
        self.subjects = _ShuffleBag([
            "a crust punk in a train yard",
            "a witchy street ritual under a bridge",
            "an abandoned hallway with graffiti",
            "a rain-soaked alley at midnight",
            "a bus stop shrine made of trash and candles",
            "cats perched on a freight train",
            "a punk cat-robot mascot caught on a cheap phone cam",
        ])

        self.styles = _ShuffleBag([
            "neon cyberpunk",
            "grunge illustration",
            "lo-fi phone photo",
            "pop art",
            "digital painting",
            "oil painting",
            "film still",
            "comic panel",
            "glitch art",
            "ink sketch",
        ])

        self.camera = _ShuffleBag([
            "dirty lens haze",
            "JPEG artifacts",
            "harsh flash falloff",
            "tilted angle",
            "grainy shadows",
            "muted colors",
            "overexposed highlights",
            "soft focus",
            "motion blur",
        ])

        self.mood = _ShuffleBag([
            "paranoid and electric",
            "quiet and uncanny",
            "rowdy and chaotic",
            "tender but feral",
            "dreamlike and wrong in a cool way",
        ])

        self.lighting = _ShuffleBag([
            "sodium-vapor streetlights",
            "flickering fluorescent buzz",
            "neon spill and wet pavement reflections",
            "moonlight with deep shadows",
            "headlights cutting through fog",
        ])

        self.composition = _ShuffleBag([
            "tight close-up",
            "wide establishing shot",
            "off-center framing",
            "candid snapshot composition",
            "low angle like a menace",
        ])

        self.texture = _ShuffleBag([
            "heavy film grain",
            "dust and scratches",
            "posterized colors",
            "chromatic aberration",
            "compression smear",
        ])

    # -------------------------
    # State I/O
    # -------------------------
    def _load_state(self) -> None:
        try:
            p = Path(self.state_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                self.state.used_hashes = set(data.get("used_hashes", []))
                self.state.recent_prompts = data.get("recent_prompts", [])[-50:]
        except Exception:
            self.state = _State()

    def _save_state(self) -> None:
        try:
            p = Path(self.state_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "used_hashes": sorted(list(self.state.used_hashes))[-2000:],
                "recent_prompts": self.state.recent_prompts[-50:],
            }
            p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass

    # -------------------------
    # Prompt building
    # -------------------------
    def _build_prompt(self, element_count: int) -> str:
        """
        Builds a prompt by sampling 'element_count' draws from multiple pools.
        """
        # Order matters, so it reads like a prompt not like a junk drawer
        pools = [
            ("subject", self.subjects),
            ("style", self.styles),
            ("mood", self.mood),
            ("lighting", self.lighting),
            ("composition", self.composition),
            ("camera", self.camera),
            ("texture", self.texture),
        ]

        # Always include subject + style at minimum
        chosen = [
            f"{self.subjects.draw()}",
            f"in {self.styles.draw()} style",
        ]

        # Remaining slots pull from the other pools
        extras = pools[2:]  # mood onward
        while len(chosen) < element_count:
            label, bag = random.choice(extras)
            value = bag.draw()

            # keep it readable
            if label in ("mood",):
                chosen.append(f"mood: {value}")
            elif label in ("lighting",):
                chosen.append(f"lighting: {value}")
            elif label in ("composition",):
                chosen.append(f"composition: {value}")
            else:
                chosen.append(value)

        # Make it a single clean sentence
        return ", ".join(chosen).strip() + "."

    def next_prompt(self, paid: bool = False) -> str:
        """
        paid=False -> 3–5 elements
        paid=True  -> 6–10 elements
        """
        min_e, max_e = (6, 10) if paid else (3, 5)

        for _ in range(50):
            element_count = random.randint(min_e, max_e)
            prompt = self._build_prompt(element_count=element_count)
            h = _sha1(prompt)
            if h not in self.state.used_hashes:
                self.state.used_hashes.add(h)
                self.state.recent_prompts.append(prompt)
                self._save_state()
                return prompt

        return "a gritty candid punk photo with old-camera artifacts."

    def reset(self) -> None:
        self.state = _State()
        self._save_state()

