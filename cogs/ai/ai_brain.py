import os
import re
from collections import defaultdict, deque
from pathlib import Path
from typing import Deque, Dict, List, Tuple, Optional, Any

import discord
from discord.ext import commands

from config.settings import CREATOR_ID, openai_client
from services.ai.engine import AIEngine
from services.ai.prompt_builder import PromptContext, build_system_prompt
from services.ai.memory_store import MemoryStore, MemoryStoreConfig
from services.permissions.access import is_paid


# -------------------------
# ENV / DEFAULTS
# -------------------------
TEXT_MODEL = os.getenv("KATBOT_TEXT_MODEL", "gpt-5-mini")
IMAGE_MODEL = os.getenv("KATBOT_IMAGE_MODEL", "gpt-image-1-mini")

TEMPERATURE = float(os.getenv("KATBOT_TEMPERATURE", "1.0"))
MAX_COMPLETION_TOKENS = int(os.getenv("KATBOT_MAX_COMPLETION_TOKENS", "1500"))
MAX_TURNS = int(os.getenv("KATBOT_MAX_TURNS", "15"))


# -------------------------
# HELPERS
# -------------------------
def strip_bot_mentions(text: str, bot_id: int) -> str:
    if not text:
        return ""
    text = text.replace(f"<@{bot_id}>", "").replace(f"<@!{bot_id}>", "")
    return text.strip()


def convo_key(message: discord.Message) -> str:
    """
    History bucket:
    - DMs: per-user
    - Guilds: per-channel
    """
    if message.guild is None:
        return f"dm:{message.author.id}"
    return f"guild:{message.guild.id}:chan:{message.channel.id}"


def build_user_content(user_text: str, image_urls: List[str]) -> Any:
    """
    OpenAI chat content format:
    - if images exist, use multimodal list
    - else plain string
    """
    user_text = user_text or ""
    if not image_urls:
        return user_text

    content: List[Dict[str, Any]] = [{"type": "text", "text": user_text}]
    for url in image_urls:
        content.append({"type": "image_url", "image_url": {"url": url}})
    return content


def extract_memory_tags(reply: str) -> Tuple[str, List[str]]:
    """
    Supports: [MEMORY: ...]
    Removes tags from visible output and returns list of memory strings.
    """
    if not reply:
        return "", []
    mems = re.findall(r"\[MEMORY:\s*(.*?)\]", reply, flags=re.IGNORECASE | re.DOTALL)
    cleaned = re.sub(r"\[MEMORY:.*?\]", "", reply, flags=re.IGNORECASE | re.DOTALL).strip()
    mems = [m.strip() for m in mems if m and m.strip()]
    return cleaned, mems


# =========================================================
# AI BRAIN COG
# =========================================================
class AIBrain(commands.Cog):
    """
    Listener-based chat brain:
    - Responds in DMs
    - Responds when mentioned
    - Responds when replied-to
    - Injects server protocols + user memory into system prompt
    - Keeps a rolling short conversation history per channel/DM
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot

        if openai_client is None:
            raise RuntimeError("openai_client is None. Check config/settings.py and OPENAI_API_KEY.")

        self.engine = AIEngine(
            openai_client=openai_client,
            text_model=TEXT_MODEL,
            image_model=IMAGE_MODEL,
            max_completion_tokens=MAX_COMPLETION_TOKENS,
            temperature=TEMPERATURE,
        )

        self.store = MemoryStore(
            MemoryStoreConfig(
                user_memory_path=Path("data/ai/user_memory.json"),
                server_protocol_path=Path("data/ai/server_protocols.json"),
            )
        )

        self.history: Dict[str, Deque[Dict[str, Any]]] = defaultdict(
            lambda: deque(maxlen=MAX_TURNS * 2)
        )

    async def send_large_message(self, channel: discord.abc.Messageable, text: str) -> None:
        if not text:
            return
        chunks = [text[i : i + 1900] for i in range(0, len(text), 1900)]
        for c in chunks:
            await channel.send(c)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not self.bot.user:
            return

        bot_id = self.bot.user.id

        is_reply = False
        if message.reference and message.reference.resolved:
            ref = message.reference.resolved
            if isinstance(ref, discord.Message) and ref.author:
                is_reply = (ref.author.id == bot_id)

        mentioned = (
            f"<@{bot_id}>" in (message.content or "")
            or f"<@!{bot_id}>" in (message.content or "")
            or is_reply
            or message.guild is None
        )

        if not mentioned:
            return

        content_text = strip_bot_mentions(message.content or "", bot_id)
        if not content_text and not message.attachments:
            return

        image_urls = [
            att.url
            for att in (message.attachments or [])
            if att.content_type and "image" in att.content_type
        ]

        guild_id = message.guild.id if message.guild else None
        creator = (message.author.id == CREATOR_ID)

        member = message.author if isinstance(message.author, discord.Member) else None
        paid = is_paid(member)

        user_memory = self.store.get_user_memory_lines(message.author.id)
        server_protocols = self.store.get_server_protocol_lines(guild_id) if guild_id else []

        ctx = PromptContext(
            user_id=message.author.id,
            guild_id=guild_id,
            is_creator=creator,
            is_paid=paid,
            user_memory_lines=user_memory,
            server_protocol_lines=server_protocols,
            vision_notes=(
                "If the user includes images, you may describe what you see and answer questions about them. "
                "Do not invent details that are not visible."
                if image_urls else None
            ),
        )

        system_prompt = build_system_prompt(ctx)

        key = convo_key(message)
        msgs: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        msgs.extend(list(self.history[key]))

        user_payload = build_user_content(content_text, image_urls)
        msgs.append({"role": "user", "content": user_payload})

        try:
            async with message.channel.typing():
                reply = await self.engine.generate_chat(msgs)

            if not reply or not reply.strip():
                msgs.append({
                    "role": "system",
                    "content": "Your response must include actual text. Do not return only tags or empty output."
                })
                async with message.channel.typing():
                    reply = await self.engine.generate_chat(msgs)

            if not reply:
                reply = "…I tried to respond and the thought slipped away. Try again."

            cleaned, mems = extract_memory_tags(reply)
            for m in mems:
                self.store.add_user_memory_line(message.author.id, m)

            self.history[key].append({"role": "user", "content": user_payload})
            self.history[key].append({"role": "assistant", "content": cleaned})

            await self.send_large_message(message.channel, cleaned)

        except Exception as e:
            print(f"Chat Error: {e}")
            try:
                await message.reply(f"System crash: {type(e).__name__}: {e} 💀")
            except Exception:
                pass


async def setup(bot: commands.Bot):
    await bot.add_cog(AIBrain(bot))

