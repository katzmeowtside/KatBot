import base64
import tempfile
from io import BytesIO
from typing import Tuple, Optional

import discord
from discord.ext import commands

from services.permissions.access import RULES, is_paid
from config.settings import (
    KATBOT_IMAGE_EDIT_MODEL,
    openai_client,
    PREFIX,
)


class Art(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # -------------------------
    # PROMPT CONTENT DETERMINATIONS
    # -------------------------
    def _prompt_complexity_score(self, prompt: str) -> int:
        import re

        if not prompt:
            return 0

        p = prompt.strip()
        words = re.findall(r"\w+", p.lower())
        word_count = len(words)
        char_count = len(p)

        score = 0

        # Length-based
        if word_count > 60:
            score += 2
        if word_count > 100:
            score += 2
        if char_count > 500:
            score += 2
        if char_count > 900:
            score += 2

        # Lots of constraints/lists
        comma_count = p.count(",")
        if comma_count >= 8:
            score += 1
        if comma_count >= 15:
            score += 2

        # Detail markers
        markers = [
            "negative prompt", "neg prompt", "seed", "sampler", "cfg", "steps",
            "aspect ratio", "ar ", "iso", "shutter", "aperture", "f/", "lens",
            "35mm", "50mm", "camera", "photoreal", "cinematic", "depth of field",
            "bokeh", "identity lock", "exactly", "must not", "do not", "preserve",
            "same face", "same hair", "no beautification", "lighting", "color palette",
            "composition"
        ]
        hits = sum(1 for m in markers if m in p.lower())
        score += min(6, hits)

        return score

    def _is_prompt_too_detailed_for_free(self, prompt: str) -> bool:
        import re

        FREE_MAX_WORDS = 80
        FREE_MAX_CHARS = 600
        FREE_COMPLEXITY_SCORE_LIMIT = 5

        p = (prompt or "").strip()
        word_count = len(re.findall(r"\w+", p))
        char_count = len(p)
        score = self._prompt_complexity_score(p)

        if word_count > FREE_MAX_WORDS:
            return True
        if char_count > FREE_MAX_CHARS:
            return True
        if score >= FREE_COMPLEXITY_SCORE_LIMIT:
            return True
        return False

    # -------------------------
    # Level parsing
    # -------------------------
    def _parse_edit_level(self, prompt: str) -> Tuple[int, str]:
        import re

        if not prompt:
            return 1, ""

        s = prompt.strip()

        m = re.match(r"^(?:lvl|level)\s*(\d{1,2})\s*[:\-\|\]]?\s*(.*)$", s, re.IGNORECASE)
        if m:
            lvl = int(m.group(1))
            rest = m.group(2).strip()
            return max(1, min(10, lvl)), rest

        m = re.match(r"^\[(\d{1,2})\]\s*(.*)$", s)
        if m:
            lvl = int(m.group(1))
            rest = m.group(2).strip()
            return max(1, min(10, lvl)), rest

        m = re.match(r"^(\d{1,2})\s*(?::|\-|\||\])?\s*(.*)$", s)
        if m:
            lvl = int(m.group(1))
            rest = m.group(2).strip()
            if 1 <= lvl <= 10 and rest:
                return lvl, rest

        return 1, s

    async def _get_image_bytes(self, ctx: commands.Context) -> Tuple[Optional[bytes], Optional[str]]:
        # 1) Attachment on the command message
        if ctx.message.attachments:
            att = ctx.message.attachments[0]
            try:
                return await att.read(), att.filename
            except Exception:
                return None, None

        # 2) If this message is a reply, try the referenced message
        if ctx.message.reference and ctx.message.reference.message_id:
            try:
                ref_msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                if ref_msg.attachments:
                    att = ref_msg.attachments[0]
                    return await att.read(), att.filename
            except Exception:
                pass

        return None, None

    # =========================================================
    # ART (generation) - calls AIBrain + usage_store from Core
    # =========================================================
    @commands.command(name="art", aliases=["kart"])
    async def art(self, ctx: commands.Context, *, prompt: str):
        try:
            brain = self.bot.get_cog("AIBrain")
            if not brain:
                await ctx.reply("Brain is offline. No art. 🧠💀")
                return

            if not hasattr(brain, "generate_image_file"):
                await ctx.reply("AIBrain is missing generate_image_file(). Wrong cog loaded.")
                return

            if not prompt or not prompt.strip():
                await ctx.reply(f"Usage: `{PREFIX} art <what you want to see>` 😈")
                return

            core = self.bot.get_cog("Core")
            if not core or not hasattr(core, "usage_store"):
                await ctx.reply("Core usage store not loaded. Can't enforce limits. 💀")
                return

            member = ctx.author if isinstance(ctx.author, discord.Member) else None
            paid = is_paid(member)

            # 🔒 PAYWALL: high-detail prompts
            if (not paid) and self._is_prompt_too_detailed_for_free(prompt):
                score = self._prompt_complexity_score(prompt)
                await ctx.reply(
                    "That prompt is a lil much for someone who hasn't fed me....\n"
                    "Can't generate that kind of detail on an empty stomach...Unlock premium to feed me.\n"
                    f"(complexity score: **{score}**)"
                )
                return

            # 🔒 PAYWALL: daily generation limit
            if not paid:
                used = await core.usage_store.get_gen_count_today(ctx.author.id)
                if used >= RULES.FREE_GEN_LIMIT_PER_DAY:
                    await ctx.reply(
                        f"You’ve used today’s free image drops (**{RULES.FREE_GEN_LIMIT_PER_DAY}/{RULES.FREE_GEN_LIMIT_PER_DAY}**).\n"
                        "Paywall time. Come back tomorrow or upgrade. 🧱"
                    )
                    return

            # 🎨 GENERATE
            async with ctx.typing():
                file_obj = await brain.generate_image_file(prompt.strip())

            await ctx.reply(file=file_obj)

            # ✅ Increment ONLY after success
            if not paid:
                await core.usage_store.inc_gen_count_today(ctx.author.id)

        except Exception as e:
            await ctx.reply(f"art crashed: `{type(e).__name__}: {e}` 💀")

    # =========================================================
    # ART_EDIT (edits) - OpenAI + paywall (usage_store from Core)
    # =========================================================
    @commands.command(name="art_edit", aliases=["kart_edit"])
    async def art_edit(self, ctx: commands.Context, *, prompt: str):
        if openai_client is None:
            await ctx.reply("No OpenAI key set. `OPENAI_API_KEY` is missing, so edits are dead. 🪦")
            return

        if not prompt or not prompt.strip():
            await ctx.reply(f"Usage: `{PREFIX} art_edit [level] <edit instruction>` (levels 1-10)")
            return

        img_bytes, filename = await self._get_image_bytes(ctx)
        if not img_bytes:
            await ctx.reply("Attach an image (or reply to a message with an image). I can't edit air.")
            return

        level, cleaned_prompt = self._parse_edit_level(prompt)
        if not cleaned_prompt:
            await ctx.reply("Give me an actual edit instruction after the level.")
            return

        core = self.bot.get_cog("Core")
        if not core or not hasattr(core, "usage_store"):
            await ctx.reply("Core usage store not loaded. Can't enforce limits. 💀")
            return

        member = ctx.author if isinstance(ctx.author, discord.Member) else None
        paid = is_paid(member)

        # PAYWALL CHECKS
        if not paid:
            mid_used, high_used = await core.usage_store.get_edit_counts(ctx.author.id)

            # High tier (7-10)
            if 7 <= level <= 10 and high_used >= RULES.HIGH_EDIT_FREE_LIMIT:
                await ctx.reply(
                    "You’ve used your free edits in the **7–10 chaos zone**.\n"
                    "More high-level edits are premium. The goblins want coin. 🧾👺"
                )
                return

            # Mid tier (4-6)
            if 4 <= level <= 6 and mid_used >= RULES.MID_EDIT_FREE_LIMIT:
                await ctx.reply(
                    "You’ve used up your **free chaos limit** for edit levels **4–6**.\n"
                    "Paywall time. 🧱"
                )
                return

        # Determine suffix from filename
        suffix = ".png"
        if filename:
            lower = filename.lower()
            if lower.endswith(".jpg") or lower.endswith(".jpeg"):
                suffix = ".jpg"
            elif lower.endswith(".webp"):
                suffix = ".webp"
            elif lower.endswith(".png"):
                suffix = ".png"

        try:
            await ctx.reply("Got the image. Transforming it now… 😼")
        except Exception:
            pass

        # Run edit
        try:
            async with ctx.typing():
                with tempfile.NamedTemporaryFile(delete=True, suffix=suffix) as tmp:
                    tmp.write(img_bytes)
                    tmp.flush()

                    with open(tmp.name, "rb") as f:
                        result = await openai_client.images.edit(
                            model=KATBOT_IMAGE_EDIT_MODEL,
                            image=f,
                            prompt=cleaned_prompt,
                            n=1,
                            size="auto",
                        )

            out = base64.b64decode(result.data[0].b64_json)
            await ctx.reply(file=discord.File(BytesIO(out), "art_edit.png"))

            # Increment usage only after success, only for unpaid users
            if not paid:
                if 4 <= level <= 6:
                    await core.usage_store.inc_edit_count(ctx.author.id, "mid_uses_4_6")
                elif 7 <= level <= 10:
                    await core.usage_store.inc_edit_count(ctx.author.id, "high_uses_7_10")

        except Exception as e:
            await ctx.reply(f"art_edit crashed: `{type(e).__name__}: {e}` 💀")


async def setup(bot: commands.Bot):
    await bot.add_cog(Art(bot))

