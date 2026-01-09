from services.permissions.access import RULES, is_creator, is_paid
from config.settings import (
    USAGE_FILE,
    CREATOR_ID,
    PAID_ROLE_IDS,
    KATBOT_IMAGE_EDIT_MODEL,
    openai_client,
    PREFIX,
)

from services.storage.usage_store import UsageStore


# =========================================================
# INSPIRE PROMPT GENERATOR (optional, clean)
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
        self._load_state()

        self.styles = _InspireShuffleBag([
            "neon cyberpunk", "grunge illustration", "lo-fi phone photo",
            "pop art", "digital painting", "oil painting", "film still",
            "comic panel", "glitch art", "ink sketch"
        ])
        self.subjects = _InspireShuffleBag([
            "crust punk in a train yard", "witchy street ritual", "abandoned hallway",
            "graffiti-covered underpass", "rain-soaked alley", "bus stop at midnight",
            "DIY shrine on concrete", "cats on a freight train"
        ])
        self.details = _InspireShuffleBag([
            "dirty lens haze", "JPEG artifacts", "harsh flash falloff",
            "tilted angle", "grainy shadows", "muted colors", "overexposed highlights",
            "soft focus", "motion blur"
        ])

    def _load_state(self) -> None:
        try:
            p = Path(self.state_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                data = json.loads(p.read_text(encoding="utf-8"))
                self.state.used_hashes = set(data.get("used_hashes", []))
                self.state.recent_prompts = data.get("recent_prompts", [])[-50:]
        except Exception:
            self.state = _InspireState()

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

    def next_prompt(self) -> str:
        for _ in range(50):
            prompt = (
                f"{self.subjects.draw()}, in {self.styles.draw()} style, "
                f"with {self.details.draw()}."
            )
            h = _inspire_sha1(prompt)
            if h not in self.state.used_hashes:
                self.state.used_hashes.add(h)
                self.state.recent_prompts.append(prompt)
                self._save_state()
                return prompt
        return "a gritty candid punk photo with old-camera artifacts"

    def reset(self) -> None:
        self.state = _InspireState()
        self._save_state()

_INSPIRE_GEN = _InspirePromptGen(state_path=os.path.join("data", "inspire", "state.json"))

# =========================================================
# CORE COG
# =========================================================

class Core(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.usage_lock = asyncio.Lock()

  

    # -------------------------
    # PROMPT CONTENT DETERMINATIONS
    # -------------------------
    def _prompt_complexity_score(self, prompt: str) -> int:
        """
        Higher = more detailed/specific.
        """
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

        # Tune these however you want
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
        """
        Accepts:
          "7: make it darker"
          "lvl5 add glitch"
          "[4] soften edges"
          "10 | remove text"
          "3 make it cinematic"
        Defaults to level 1.
        """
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

    # -------------------------
    # Mod/admin checks
    # -------------------------
    def _is_server_mod_or_admin(self, member: discord.Member) -> bool:
        if member.guild_permissions.administrator:
            return True
        if member.guild_permissions.manage_guild or member.guild_permissions.manage_messages:
            return True
        return any(r.permissions.manage_messages or r.permissions.administrator for r in member.roles)

    # =========================================================
    # USER-FACING INFO COMMANDS (NEW)
    # =========================================================
    @commands.command(name="usage")
    async def usage(self, ctx: commands.Context):
        """Show your current free usage counters + paid status."""
        member = ctx.author if isinstance(ctx.author, discord.Member) else None
        paid = is_paid(member)

        used_today = await self.usage_store.get_gen_count_today(ctx.author.id)
        mid_used, high_used = await self.usage_store.get_edit_counts(ctx.author.id)

        lines = [
            "**KatBot Usage**",
            f"• Paid status: **{'PAID' if paid else 'FREE'}**",
            f"• Image drops today (UTC): **{used_today}/@commands.command(name="tiers", aliases=["paywall"])
async def tiers(self, ctx: commands.Context):
    """Explain the paywall rules in plain language."""
    lines = [
        "**KatBot Paywall Rules**",
        f"• **Image generation**: FREE gets **{RULES.FREE_GEN_LIMIT_PER_DAY}/day** (UTC). Paid bypasses.",
        "• **Edits 1–3**: always free.",
        f"• **Edits 4–6**: first **{RULES.MID_EDIT_FREE_LIMIT} total** free per user, then paywalled.",
        f"• **Edits 7–10**: first **{RULES.HIGH_EDIT_FREE_LIMIT} total** free per user, then paywalled.",
        "",
        "Examples:",
        f"• `{PREFIX} art a cat made of scrap metal`",
        f"• `{PREFIX} art_edit 5: make it more glitchy` (attach an image)",
    ]
    await ctx.reply("\n".join(lines))
{RULES.FREE_GEN_LIMIT_PER_DAY  if not paid else '∞'}**",
            f"• Edits used (levels 4–6): **{mid_used}/{RULES.MID_EDIT_FREE_LIMIT if not paid else '∞'}**",
            f"• Edits used (levels 7–10): **{high_used}/{RULES.HIGH_EDIT_FREE_LIMIT if not paid else '∞'}**",
    ]
    await ctx.reply("\n".join(lines))


    @commands.command(name="tiers", aliases=["paywall"])
    async def tiers(self, ctx: commands.Context):
        """Explain the paywall rules in plain language."""
        lines = [
            "**KatBot Paywall Rules**",
            f"• **Image generation**: FREE gets **{GEN_FREE_PER_DAY}/day** (UTC). Paid bypasses.",
            f"• **Edits {1}–{FREE_TIER_MAX_LEVEL}**: always free.",
            f"• **Edits {MID_TIER_MIN_LEVEL}–{MID_TIER_MAX_LEVEL}**: first **{MID_TIER_FREE_USES} total** free per user, then paywalled.",
            f"• **Edits {HIGH_TIER_MIN_LEVEL}–{HIGH_TIER_MAX_LEVEL}**: first **{HIGH_TIER_FREE_USES} total** free per user, then paywalled.",
            "",
            f"Examples:",
            f"• `{PREFIX} art a cat made of scrap metal`",
            f"• `{PREFIX} art_edit 5: make it more glitchy` (attach an image)",
        ]
        await ctx.reply("\n".join(lines))

    @commands.command(name="edit_levels", aliases=["levels"])
    async def edit_levels(self, ctx: commands.Context):
        """Explain what edit levels mean."""
        lines = [
            "**Edit Level Guide (1–10)**",
            f"• **1–{FREE_TIER_MAX_LEVEL}**: small tweaks (color, contrast, mild style shift).",
            f"• **{MID_TIER_MIN_LEVEL}–{MID_TIER_MAX_LEVEL}**: heavy style changes (glitch, painterly, surreal, bigger transformations).",
            f"• **{HIGH_TIER_MIN_LEVEL}–{HIGH_TIER_MAX_LEVEL}**: destructive chaos (major rework, big stylistic overhaul, risk of things changing hard).",
            "",
            "Format supported:",
            f"• `{PREFIX} art_edit 7: add harsh glitch + distortion`",
            f"• `{PREFIX} art_edit lvl5 add neon cyberpunk lighting`",
            f"• `{PREFIX} art_edit [4] soften edges`",
        ]
        await ctx.reply("\n".join(lines))

    @commands.command(name="about")
    async def about(self, ctx: commands.Context):
        """Basic bot info."""
        model = KATBOT_IMAGE_EDIT_MODEL
        paid_roles = "configured" if PAID_ROLE_IDS else "name-heuristic fallback"
        lines = [
            "**KatBot**",
            f"• Creator bypass ID: `{CREATOR_ID}`",
            f"• Image edit model env: `{model}`",
            f"• Paid role detection: **{paid_roles}**",
            "",
            f"Core commands:",
            f"• `{PREFIX} art <prompt>` (aliases: `{PREFIX} kart`)",
            f"• `{PREFIX} art_edit [level] <instruction>` (aliases: `{PREFIX} kart_edit`) (attach image)",
            f"• `{PREFIX} inspire`",
        ]
        await ctx.reply("\n".join(lines))

    @commands.command(name="status")
    async def status(self, ctx: commands.Context):
        """Quick operational status check."""
        brain = self.bot.get_cog("AIBrain")
        brain_ok = bool(brain and hasattr(brain, "generate_image_file"))

        edits_ok = openai_client is not None
        usage_ok = USAGE_FILE.exists()

        lines = [
            "**KatBot Status**",
            f"• AIBrain loaded: **{'YES' if brain_ok else 'NO'}**",
            f"• Image edits available: **{'YES' if edits_ok else 'NO'}**",
            f"• usage.json present: **{'YES' if usage_ok else 'NO (will be created on first write)'}**",
            f"• Paid role IDs configured: **{'YES' if bool(PAID_ROLE_IDS) else 'NO (fallback name matching)'}**",
            f"• PID: `{os.getpid()}`",
        ]
        await ctx.reply("\n".join(lines))

    @commands.command(name="khelp", aliases=["kcommands"])
    async def khelp(self, ctx: commands.Context):
        """Safe help command that doesn't conflict with discord.py default help."""
        lines = [
            "**KatBot Commands**",
            f"• `{PREFIX} art <prompt>` (aka `kart`)",
            f"• `{PREFIX} art_edit [level] <instruction>` (aka `kart_edit`) (attach an image or reply to one)",
            f"• `{PREFIX} inspire`",
            f"• `{PREFIX} usage`",
            f"• `{PREFIX} tiers` (aka `paywall`)",
            f"• `{PREFIX} edit_levels` (aka `levels`)",
            f"• `{PREFIX} about`",
            f"• `{PREFIX} status`",
        ]

        # Mod/Admin extras
        member = ctx.author if isinstance(ctx.author, discord.Member) else None
        if member and self._is_server_mod_or_admin(member):
            lines += [
                "",
                "**Mod/Admin**",
                f"• `{PREFIX} purge <amount>`",
                f"• `{PREFIX} nuke @user [limit]`",
            ]

        # Owner extras
        is_owner = False
        try:
            is_owner = await self.bot.is_owner(ctx.author)
        except Exception:
            is_owner = False

        if is_owner:
            lines += [
                "",
                "**Owner**",
                f"• `{PREFIX} reload`",
                f"• `{PREFIX} shutdown`",
                f"• `{PREFIX} at <text>`",
                f"• `{PREFIX} atreply <message_id> <text>`",
                f"• `{PREFIX} usage_reset @user`",
                f"• `{PREFIX} inspire_reset`",
            ]

        await ctx.reply("\n".join(lines))

    # =========================================================
    # OWNER COMMANDS
    # =========================================================
    @commands.command()
    @commands.is_owner()
    async def shutdown(self, ctx: commands.Context):
        await ctx.send("Shutting down.")
        await self.bot.close()

    @commands.command()
    @commands.is_owner()
    async def reload(self, ctx: commands.Context):
        extensions = ["cogs.witchcraft", "cogs.ai_brain", "cogs.core"]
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
        try:
            await ctx.message.delete()
        except Exception:
            pass
        await ctx.send(text)

    @commands.command(name="atreply")
    @commands.is_owner()
    async def atreply(self, ctx: commands.Context, message_id: int, *, text: str):
        try:
            msg = await ctx.channel.fetch_message(message_id)
            await msg.reply(text)
        except Exception as e:
            await ctx.send(f"Could not reply: `{type(e).__name__}: {e}`")

    @commands.command(name="usage_reset", aliases=["reset_usage", "paywall_reset"])
    @commands.is_owner()
    async def usage_reset(self, ctx: commands.Context, member: discord.Member):
        """
        Owner-only: resets a user's paywall counters in usage.json
        - mid_uses_4_6
        - high_uses_7_10
        """
        async with self.usage_lock:
            data = self._load_usage()
            users = data.setdefault("users", {})
            key = str(member.id)

            if key not in users:
                await ctx.reply(f"No usage record found for {member.mention}. Nothing to reset.")
                return

            # Reset only the counters we use for paywall
            u = users.get(key, {})
            u["mid_uses_4_6"] = 0
            u["high_uses_7_10"] = 0
            users[key] = u

            self._save_usage(data)

        await ctx.reply(
            f"Reset paywall counters for {member.mention}.\n"
            f"(4–6 free counter + 7–10 one-free counter restored.)"
        )

    # =========================================================
    # MOD COMMANDS
    # =========================================================
    @commands.command(name="nuke")
    @commands.check(lambda ctx: isinstance(ctx.author, discord.Member) and ctx.cog._is_server_mod_or_admin(ctx.author))
    async def nuke(self, ctx: commands.Context, member: discord.Member, limit: int = 200):
        deleted = []
        async for msg in ctx.channel.history(limit=limit):
            if msg.author.id == member.id:
                deleted.append(msg)
        for msg in deleted:
            try:
                await msg.delete()
            except Exception:
                pass
        await ctx.send(f"Nuked {len(deleted)} messages from {member.display_name}. ☢️", delete_after=5)

    @commands.command(name="purge")
    @commands.check(lambda ctx: isinstance(ctx.author, discord.Member) and ctx.cog._is_server_mod_or_admin(ctx.author))
    async def purge(self, ctx: commands.Context, amount: int):
        if amount <= 0:
            await ctx.send("Give me a real number. I can't delete nothing. 🙄", delete_after=5)
            return
        deleted = await ctx.channel.purge(limit=amount + 1)
        await ctx.send(f"Purged {len(deleted) - 1} messages. 🧹", delete_after=5)

    # =========================================================
    # ART (generation) - calls AIBrain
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

            member = ctx.author if isinstance(ctx.author, discord.Member) else None
            is_paid = self._is_paid(member)

            # 🔒 PAYWALL: high-detail prompts
            if not is_paid and self._is_prompt_too_detailed_for_free(prompt):
                score = self._prompt_complexity_score(prompt)
                await ctx.reply(
                    "That prompt is a lil much for someone who hasn't fed me....\n"
                    "Can't generate that kind of detail on an empty stomach...Unlock premium to feed me.\n"
                    f"(complexity score: **{score}**)"
                )
                return

            # 🔒 PAYWALL: daily generation limit
            if not is_paid:
                used = await self._get_gen_count_today(ctx.author.id)
                if used >= GEN_FREE_PER_DAY:
                    await ctx.reply(
                        f"You’ve used today’s free image drops (**{GEN_FREE_PER_DAY}/{GEN_FREE_PER_DAY}**).\n"
                        "Paywall time. Come back tomorrow or upgrade. 🧱"
                    )
                    return

            # 🎨 GENERATE
            async with ctx.typing():
                file_obj = await brain.generate_image_file(prompt.strip())

            await ctx.reply(file=file_obj)

            # ✅ Increment ONLY after success
            if not is_paid:
                await self.usage_store.inc_gen_count_today(ctx.author.id)

        except Exception as e:
            await ctx.reply(f"art crashed: `{type(e).__name__}: {e}` 💀")

    # =========================================================
    # ART_EDIT (edits) - OpenAI + paywall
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

        member = ctx.author if isinstance(ctx.author, discord.Member) else None
        is_paid = self._is_paid(member)

        # PAYWALL CHECKS
        if not is_paid:
            mid_used, high_used = self.usage_store.get_edit_counts(ctx.author.id)

            # High tier (7-10): 1 free total, then paywalled
            if HIGH_TIER_MIN_LEVEL <= level <= HIGH_TIER_MAX_LEVEL:
                if high_used >= HIGH_TIER_FREE_USES:
                    await ctx.reply(
                        "You’ve used your **one free** edit in the **7–10 chaos zone**.\n"
                        "More high-level edits are premium. The goblins want coin. 🧾👺"
                    )
                    return

            # Mid tier (4-6): 5 free total, then paywalled
            if MID_TIER_MIN_LEVEL <= level <= MID_TIER_MAX_LEVEL:
                if mid_used >= MID_TIER_FREE_USES:
                    await ctx.reply(
                        "You’ve used up your **free chaos limit** for edit levels **4–6**.\n"
                        "Paywall time. 🧱"
                    )
                    return

            # Levels 1-3: always free, no gate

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

        # Tell the user we're working on it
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
            if not is_paid:
                if MID_TIER_MIN_LEVEL <= level <= MID_TIER_MAX_LEVEL:
                    await self.usage_store.inc_edit_count(ctx.author.id, "mid_uses_4_6")
                elif HIGH_TIER_MIN_LEVEL <= level <= HIGH_TIER_MAX_LEVEL:
                    await self.usage_store.inc_edit_count(ctx.author.id, "high_uses_7_10")

        except Exception as e:
            await ctx.reply(f"art_edit crashed: `{type(e).__name__}: {e}` 💀")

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
    # INSPIRE
    # =========================================================
    @commands.command(name="inspire")
    async def inspire(self, ctx: commands.Context):
        await ctx.reply(_INSPIRE_GEN.next_prompt())

    @commands.command(name="inspire_reset")
    @commands.is_owner()
    async def inspire_reset(self, ctx: commands.Context):
        _INSPIRE_GEN.reset()
        await ctx.reply("Inspire prompt memory wiped. Fresh chaos. 🧼✨")


async def setup(bot: commands.Bot):
    await bot.add_cog(Core(bot))
