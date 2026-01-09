import os
import sys
import asyncio
import signal
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

# -------------------- CONFIG --------------------

INTENTS = discord.Intents.default()
INTENTS.message_content = True
INTENTS.members = True

LOCK_FILE = Path("katbot.lock")

# Accept either env var because env vars love to lie
DISCORD_TOKEN = os.getenv("DISCORD_BOT_TOKEN") or os.getenv("DISCORD_TOKEN")

if not DISCORD_TOKEN:
    raise RuntimeError("Discord token not found. Set DISCORD_BOT_TOKEN or DISCORD_TOKEN.")

# -------------------- BOT CLASS --------------------


class KatBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix="!",
            intents=INTENTS,
            help_command=None,
        )

    async def setup_hook(self):
        """
        Centralized cog loading.

        NOTE:
        - An extension string is "folder.folder.filename" (without .py)
        - Every folder in that path must have __init__.py
        - The target module must have: async def setup(bot): ...
        """

        # Core stuff you should have right now
        required_cogs = [
            "cogs.core",
            "cogs.ai.ai_brain",
            "cogs.misc.witchcraft",
            "cogs.art.art",
            "cogs.mod.moderation
            "cogs.owner.owner"
        ]

        for cog in required_cogs:
            try:
                await self.load_extension(cog)
                print(f"[OK] Loaded {cog}")
            except Exception as e:
                # Required means: if this fails, your bot is basically useless
                print(f"[FAIL] REQUIRED cog could not load: {cog} -> {type(e).__name__}: {e}")

        for cog in optional_cogs:
            try:
                await self.load_extension(cog)
                print(f"[OK] Loaded {cog}")
            except Exception as e:
                # Optional means: we don't die over it
                print(f"[WARN] Optional cog not loaded: {cog} -> {type(e).__name__}: {e}")

    async def close(self):
        if LOCK_FILE.exists():
            LOCK_FILE.unlink()
        await super().close()


# -------------------- LOCK HANDLING --------------------


def create_lock():
    if LOCK_FILE.exists():
        print("Another instance of KatBot is already running.")
        sys.exit(1)
    LOCK_FILE.write_text(str(os.getpid()))


def cleanup_lock(*_):
    if LOCK_FILE.exists():
        LOCK_FILE.unlink()
    sys.exit(0)


# -------------------- MAIN --------------------


def main():
    create_lock()

    bot = KatBot()

    signal.signal(signal.SIGINT, cleanup_lock)
    signal.signal(signal.SIGTERM, cleanup_lock)

    try:
        asyncio.run(bot.start(DISCORD_TOKEN))
    except KeyboardInterrupt:
        cleanup_lock()
    except Exception as e:
        print(f"Fatal error: {type(e).__name__}: {e}")
        cleanup_lock()


if __name__ == "__main__":
    main()

