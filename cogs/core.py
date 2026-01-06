import os
import json
import time
import random
import hashlib
import base64
import tempfile
from dataclasses import dataclass, field
from typing import List, Set, Tuple, Optional
from io import BytesIO

import discord
from discord.ext import commands
from openai import AsyncOpenAI


# =========================================================
# INSPIRE PROMPT GENERATOR (persistent, non-repeating)
# =========================================================

def _inspire_sha1(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()


@dataclass
class _InspireShuffleBag:
    items: List[str]
    bag: List[str] = field(default_factory=list)

    def draw(self) -> str:
        if not self.bag:
            self.bag = self.items[:]
            random.shuffle(self.bag)
        return self.bag.pop()


@dataclass
class _InspireState:
    used_hashes: Set[str] = field(default_factory=set)
    recent_prompts: List[str] = field(default_factory=list)


class _InspirePromptGen:
    def __init__(self, state_path: str):
        self.state_path = state_path
        self.state = _InspireState()

        self.styles = [
            "Photorealistic", "hyperrealistic", "impressionistic", "expressionistic", "surrealist",
            "minimalist", "abstract", "art deco", "art nouveau", "baroque", "rococo", "classical",
            "renaissance", "romanticism", "ukiyo-e", "comic book", "manga", "anime", "cartoon",
            "pixel art", "vector art", "low poly", "cyberpunk", "steampunk", "biopunk", "fantasy",
            "sci-fi", "vintage", "retro", "polaroid", "35mm film", "long exposure", "black and white",
            "monochrome", "sepia", "matte painting", "digital painting", "oil painting", "watercolor",
            "charcoal sketch", "pencil drawing", "ink wash", "lithograph", "woodcut", "stained glass",
            "claymation", "CGI", "3D render", "vaporwave",
        ]
        self.styles_bag = _InspireShuffleBag(self.styles)

        self.subjects = [
            "a lone traveler", "an elderly woman", "a punk guitarist", "a masked courier",
            "a sleepy orange-and-white cat", "a cybernetic street vendor", "a forest witch",
            "a deep-sea diver", "a child holding a lantern", "a towering mech pilot",
            "a tired bartender", "a scientist in a cluttered lab", "a dragon-scarred knight",
            "a librarian guarding a forbidden archive", "a ballerina with ink-stained hands",
            "a detective with a broken umbrella", "a monk in quiet meditation",
            "a sentient vending machine", "a stray dog wearing a bandana",
        ]

        self.settings = [
            "on a rain-slick city street", "inside a candlelit apothecary",
            "in an abandoned train yard", "at the edge of a glowing forest",
            "in a cramped studio apartment", "beneath a massive stone cathedral",
            "on a desert highway at dusk", "in a misty mountain village",
            "in a neon arcade at midnight", "on a floating market over dark water",
            "in a quiet snow-covered alley", "inside a sunlit greenhouse full of vines",
            "in a vast underground library", "in a cluttered mechanic’s garage",
            "on a stormy coastline",
        ]

        self.visual_hooks = [
            "dust motes drifting through a sunbeam", "neon signs reflecting in puddles",
            "smoke curling from incense", "bioluminescent spores in the air",
            "a faint hologram flickering", "tangled cables and handwritten notes",
            "a soft glow from glass bottles", "wind tugging at loose fabric",
            "cracked tiles and peeling paint", "tiny sparks in the background",
            "a distant silhouette barely visible", "graffiti layered over old posters",
        ]

        self.actions = [
            "studying an open leather-bound tome", "adjusting a cracked pair of goggles",
            "holding a small object up to the light", "walking away without looking back",
            "leaning in close, listening carefully", "reaching toward something just out of frame",
            "standing completely still as the world blurs", "laughing quietly to themselves",
            "lighting a match with shaking fingers", "making eye contact with the viewer",
        ]

        self._load_state()

    def _ensure_dir(self) -> None:
        d = os.path.dirname(self.state_path)
        if d:
            os.makedirs(d, exist_ok=True)

    def _load_state(self) -> None:
        self._ensure_dir()
        if not os.path.exists(self.state_path):
            return
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            self.state.used_hashes = set(raw.get("used_hashes", []))
            self.state.recent_prompts = list(raw.get("recent_prompts", []))
        except Exception:
            self.state = _InspireState()

    def _save_state(self) -> None:
        self._ensure_dir()
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "used_hashes": list(self.state.used_hashes),
                    "recent_prompts": self.state.recent_prompts[-50:],
                    "saved_at": int(time.time()),
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

    def unique_prompt(self) -> str:
        while True:
            style = self.styles_bag.draw()
            prompt = (
                f"{random.choice(self.subjects)} {random.choice(self.settings)}, "
                f"{random.choice(self.actions)}, {random.choice(self.visual_hooks)}. "
                f"Style: {style}."
            )
            h = _inspire_sha1(prompt)
            if h not in self.state.used_hashes:
                self.state.used_hashes.add(h)
                self.state.recent_prompts.append(prompt)
                self._save_state()
                return prompt

    def reset(self) -> None:
        self.state = _InspireState()
        self._save_state()


_INSPIRE_GEN = _InspirePromptGen(
    state_path=os.path.join("data", "inspire", "state.json")
)


# =========================================================
# OPENAI CLIENT (art_edit)
# =========================================================

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
KATBOT_IMAGE_EDIT_MODEL = os.getenv("KATBOT_IMAGE_MODEL", "gpt-image-1")
_openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None


# =========================================================
# CORE COG
# =========================================================

class Core(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- PERMISSION HELPER ----------
    def _is_server_mod_or_admin(self, member: discord.Member) -> bool:
        # Bot owner always allowed
        if self.bot.owner_id and member.id == self.bot.owner_id:
            return True

        perms = member.guild_permissions
        if perms.administrator or perms.manage_messages:
            return True

        # Role name fallback (because servers love chaos)
        role_names = {r.name.lower() for r in member.roles}
        keywords = ("admin", "mod", "moderator", "staff")
        return any(k in rn for rn in role_names for k in keywords)

    # ---------- MANAGEMENT COMMANDS ----------
    @commands.command()
    @commands.is_owner()
    async def shutdown(self, ctx: commands.Context):
        await ctx.send("Shutting down.")
        await self.bot.close()

    @commands.command()
    @commands.is_owner()
    async def reload(self, ctx: commands.Context):
        extensions = ["cogs.witchcraft", "cogs.ai_brain"]
        failed = []
        for ext in extensions:
            try:
                await self.bot.reload_extension(ext)
            except Exception as e:
                failed.append(f"{ext}: {type(e).__name__}: {e}")

        if failed:
            await ctx.send(f"Reloaded. Failed: {', '.join(failed)}")
        else:
            await ctx.send(f"Reloaded successfully. PID={os.getpid()}")

    @commands.command(name="at")
    @commands.is_owner()
    async def at(self, ctx: commands.Context, *, text: str):
        await ctx.message.delete()
        await ctx.send(text)

    @commands.command(name="atreply")
    @commands.is_owner()
    async def atreply(self, ctx: commands.Context, *, text: str):
        await ctx.message.delete()
        if ctx.message.reference and isinstance(ctx.message.reference.resolved, discord.Message):
            await ctx.message.reference.resolved.reply(text, mention_author=False)
        else:
            await ctx.send(text)

    @commands.command(name="nuke")
    @commands.check(lambda ctx: isinstance(ctx.author, discord.Member) and ctx.cog._is_server_mod_or_admin(ctx.author))
    async def nuke_user(self, ctx: commands.Context, member: discord.Member, amount: int = 100):
        if amount <= 0:
            await ctx.send("If you don't want to delete anything, stop wasting my time. 🙄", delete_after=5)
            return

        def is_target(m: discord.Message) -> bool:
            return m.author == member

        deleted = await ctx.channel.purge(limit=amount, check=is_target)
        await ctx.send(
            f"Nuked {len(deleted)} messages from {member.display_name}. ☢️",
            delete_after=5,
        )

    @commands.command(name="purge")
    @commands.check(lambda ctx: isinstance(ctx.author, discord.Member) and ctx.cog._is_server_mod_or_admin(ctx.author))
    async def purge(self, ctx: commands.Context, amount: int):
        if amount <= 0:
            await ctx.send("Give me a real number. I can't delete nothing. 🙄", delete_after=5)
            return

        deleted = await ctx.channel.purge(limit=amount + 1)
        await ctx.send(f"Purged {len(deleted) - 1} messages. 🧹", delete_after=5)

    # ---------- ART COMMANDS ----------
    @commands.command(name="art", aliases=["kart"])
    async def art(self, ctx: commands.Context, *, prompt: str):
        brain = self.bot.get_cog("AIBrain")
        if not brain:
            await ctx.reply("Brain is offline. No art. 🧠💀")
            return

        if not hasattr(brain, "generate_image_file"):
            await ctx.reply("AIBrain is missing generate_image_file(). Wrong cog loaded.")
            return

        if not prompt or not prompt.strip():
            await ctx.reply("Usage: `!kart <what you want to see>` 😈")
            return

        try:
            img = await brain.generate_image_file(prompt.strip())
            await ctx.reply(f"**Prompt:** {prompt.strip()}", file=img)
        except Exception as e:
            await ctx.reply(f"art crashed: `{type(e).__name__}: {e}` 💀")

    @commands.command(name="art_edit", aliases=["kart_edit"])
    async def art_edit(self, ctx: commands.Context, *, prompt: str):
        await ctx.reply("Art edit received, gimme a sec to transform it 😼")

        if _openai_client is None:
            await ctx.reply("OPENAI_API_KEY missing.")
            return

        if not prompt or not prompt.strip():
            await ctx.reply("Usage: `!kart_edit <what to change>` (attach or reply to an image) 🙄")
            return

        img_bytes, filename = await self._get_image_bytes(ctx)
        if not img_bytes:
            await ctx.reply("Attach an image or reply to a message with an image.")
            return

        suffix = ".png"
        if filename:
            lower = filename.lower()
            if lower.endswith((".jpg", ".jpeg")):
                suffix = ".jpg"
            elif lower.endswith(".webp"):
                suffix = ".webp"
            elif lower.endswith(".png"):
                suffix = ".png"

        try:
            with tempfile.NamedTemporaryFile(delete=True, suffix=suffix) as tmp:
                tmp.write(img_bytes)
                tmp.flush()

                with open(tmp.name, "rb") as f:
                    result = await _openai_client.images.edit(
                        model=KATBOT_IMAGE_EDIT_MODEL,
                        image=f,
                        prompt=prompt.strip(),
                        n=1,
                        size="auto",
                    )

            out = base64.b64decode(result.data[0].b64_json)
            await ctx.reply(file=discord.File(BytesIO(out), "art_edit.png"))

        except Exception as e:
            await ctx.reply(f"art_edit crashed: `{type(e).__name__}: {e}` 💀")

    async def _get_image_bytes(self, ctx: commands.Context) -> Tuple[Optional[bytes], Optional[str]]:
        # 1) Attachment on the command message
        if ctx.message.attachments:
            att = ctx.message.attachments[0]
            if (att.content_type and att.content_type.startswith("image/")) or att.filename.lower().endswith(
                (".png", ".jpg", ".jpeg", ".webp")
            ):
                return await att.read(), att.filename

        # 2) Attachment on the replied-to message
        if ctx.message.reference:
            ref_msg = None

            # If Discord cached it, great
            if isinstance(ctx.message.reference.resolved, discord.Message):
                ref_msg = ctx.message.reference.resolved
            else:
                # If not cached, fetch it
                try:
                    ref_msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                except Exception:
                    ref_msg = None

            if ref_msg and ref_msg.attachments:
                att = ref_msg.attachments[0]
                if (att.content_type and att.content_type.startswith("image/")) or att.filename.lower().endswith(
                    (".png", ".jpg", ".jpeg", ".webp")
                ):
                    return await att.read(), att.filename

        return None, None

    # ---------- INSPIRE ----------
    @commands.command(name="inspire")
    async def inspire(self, ctx: commands.Context):
        await ctx.send(_INSPIRE_GEN.unique_prompt())

    @commands.command(name="inspire_reset")
    @commands.is_owner()
    async def inspire_reset(self, ctx: commands.Context):
        _INSPIRE_GEN.reset()
        await ctx.send("Inspiration reset.")

    # ---------- ERRORS ----------
    @nuke_user.error
    async def nuke_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.CheckFailure):
            await ctx.send("No nuke clearance. 🖕", delete_after=5)
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send("Mention a real user.", delete_after=5)

    @purge.error
    async def purge_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.CheckFailure):
            await ctx.send("No purge clearance. 🖕", delete_after=5)


async def setup(bot: commands.Bot):
    await bot.add_cog(Core(bot))
