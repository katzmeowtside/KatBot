from __future__ import annotations

from pathlib import Path
from typing import Optional

import discord
from discord.ext import commands

from services.ai.memory_store import MemoryStore, MemoryStoreConfig
from services.inspire.prompt_gen import InspirePromptGen
from config.settings import PREFIX, CREATOR_ID
from services.permissions.access import RULES, is_paid
from services.storage.usage_store import UsageStore
from config.settings import CREATOR_ID
from services.ai.memory_store import MemoryStore
from services.permissions.access import is_creator
from cogs.owner.memory_tools import (
    show_memory,
    add_memory,
    clear_memory,
)

class OwnerTools(commands.Cog):
    """
    Owner-only utilities:
    - Manage per-user memory lines
    - Manage per-server protocol lines
    - Reset inspire generator state
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = MemoryStore(
            MemoryStoreConfig(
                user_memory_path=Path("data/ai/user_memory.json"),
                server_protocol_path=Path("data/ai/server_protocols.json"),
            )
        )
        self.inspire_gen = InspirePromptGen(state_path=str(Path("data/inspire/state.json")))

    # =========================================================
    # MEMORY (per-user)
    # =========================================================
    @commands.command(name="memory_show")
    @commands.is_owner()
    async def memory_show(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        """Show stored memory for a user (defaults to you)."""
        member = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if not member:
            await ctx.reply("No member context found.")
            return

        lines = self.store.get_user_memory_lines(member.id)
        if not lines:
            await ctx.reply(f"No memory stored for {member.mention}.")
            return

        text = "\n".join([f"{i+1}. {line}" for i, line in enumerate(lines)])
        await ctx.reply(f"**Memory for {member.mention}:**\n{text}")

    @commands.command(name="memory_add")
    @commands.is_owner()
    async def memory_add(self, ctx: commands.Context, member: discord.Member, *, line: str):
        """Add a memory line to a user."""
        line = (line or "").strip()
        if not line:
            await ctx.reply("Give me an actual memory line.")
            return

        self.store.add_user_memory_line(member.id, line)
        await ctx.reply(f"Added memory for {member.mention}.")

    @commands.command(name="memory_clear")
    @commands.is_owner()
    async def memory_clear(self, ctx: commands.Context, member: discord.Member):
        """Clear all memory for a user."""
        self.store.clear_user_memory(member.id)
        await ctx.reply(f"Cleared memory for {member.mention}.")

    # =========================================================
    # SERVER PROTOCOLS (per-guild)
    # =========================================================
    @commands.command(name="protocol_show")
    @commands.is_owner()
    async def protocol_show(self, ctx: commands.Context):
        """Show server protocol lines for this guild."""
        if not ctx.guild:
            await ctx.reply("No guild here (DMs don't have server protocols).")
            return

        lines = self.store.get_server_protocol_lines(ctx.guild.id)
        if not lines:
            await ctx.reply("No server protocols set for this guild.")
            return

        text = "\n".join([f"{i+1}. {line}" for i, line in enumerate(lines)])
        await ctx.reply(f"**Server protocols for `{ctx.guild.name}`:**\n{text}")

    @commands.command(name="protocol_add")
    @commands.is_owner()
    async def protocol_add(self, ctx: commands.Context, *, line: str):
        """Add a protocol rule for this guild."""
        if not ctx.guild:
            await ctx.reply("No guild here (DMs don't have server protocols).")
            return

        line = (line or "").strip()
        if not line:
            await ctx.reply("Give me an actual protocol line.")
            return

        self.store.add_server_protocol_line(ctx.guild.id, line)
        await ctx.reply("Added server protocol line.")

    @commands.command(name="protocol_clear")
    @commands.is_owner()
    async def protocol_clear(self, ctx: commands.Context):
        """Clear all server protocols for this guild."""
        if not ctx.guild:
            await ctx.reply("No guild here (DMs don't have server protocols).")
            return

        self.store.clear_server_protocols(ctx.guild.id)
        await ctx.reply("Cleared server protocols for this guild.")

    # =========================================================
    # INSPIRE RESET
    # =========================================================
    @commands.command(name="inspire_reset")
    @commands.is_owner()
    async def inspire_reset(self, ctx: commands.Context):
        """Reset inspire state (so prompts stop remembering old chaos)."""
        self.inspire_gen.reset()
        await ctx.reply("Inspire prompt memory wiped. Fresh chaos. 🧼✨")


async def setup(bot: commands.Bot):
    await bot.add_cog(OwnerTools(bot))

