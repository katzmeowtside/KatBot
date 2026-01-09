from __future__ import annotations

import discord
from discord.ext import commands

from services.ai.memory_store import MemoryStore, MemoryStoreConfig


class MemoryTools(commands.Cog):
    """
    Owner-only tools to manage:
    - per-user memory lines
    - per-server protocol lines
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.store = MemoryStore(
            MemoryStoreConfig(
                user_memory_path="data/ai/user_memory.json",
                server_protocol_path="data/ai/server_protocols.json",
            )
        )

    # =========================================================
    # USER MEMORY COMMANDS
    # =========================================================

    @commands.command(name="memory_show")
    @commands.is_owner()
    async def memory_show(self, ctx: commands.Context, member: discord.Member | None = None):
        """
        Show memory lines for a user.
        Usage:
          !memory_show
          !memory_show @user
        """
        target = member or (ctx.author if isinstance(ctx.author, discord.Member) else None)
        if not target:
            await ctx.reply("No valid user to show memory for.")
            return

        lines = self.store.get_user_memory_lines(target.id)
        if not lines:
            await ctx.reply(f"No memory stored for {target.mention}.")
            return

        text = "\n".join([f"{i+1}. {ln}" for i, ln in enumerate(lines)])
        await ctx.reply(f"**Memory for {target.display_name}:**\n{text}")

    @commands.command(name="memory_add")
    @commands.is_owner()
    async def memory_add(self, ctx: commands.Context, member: discord.Member, *, line: str):
        """
        Add one memory line for a user.
        Usage:
          !memory_add @user <line>
        """
        line = (line or "").strip()
        if not line:
            await ctx.reply("Give me an actual memory line to add.")
            return

        self.store.add_user_memory_line(member.id, line)
        await ctx.reply(f"Added memory for {member.mention}:\n- {line}")

    @commands.command(name="memory_set")
    @commands.is_owner()
    async def memory_set(self, ctx: commands.Context, member: discord.Member, *, lines_blob: str):
        """
        Replace a user's memory entirely.
        Provide multiple lines separated by newlines.
        Usage:
          !memory_set @user line 1
          line 2
          line 3
        """
        raw = (lines_blob or "").strip()
        if not raw:
            await ctx.reply("Send memory lines separated by newlines.")
            return

        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        self.store.set_user_memory_lines(member.id, lines)
        await ctx.reply(f"Replaced memory for {member.mention} with {len(lines)} line(s).")

    @commands.command(name="memory_clear")
    @commands.is_owner()
    async def memory_clear(self, ctx: commands.Context, member: discord.Member):
        """
        Clear all memory for a user.
        Usage:
          !memory_clear @user
        """
        self.store.clear_user_memory(member.id)
        await ctx.reply(f"Cleared memory for {member.mention}.")

    # =========================================================
    # SERVER PROTOCOL COMMANDS
    # =========================================================

    @commands.command(name="protocol_show")
    @commands.is_owner()
    async def protocol_show(self, ctx: commands.Context):
        """
        Show protocol lines for this server.
        Usage:
          !protocol_show
        """
        if not ctx.guild:
            await ctx.reply("No server context here (DM). Protocols are server-only.")
            return

        lines = self.store.get_server_protocol_lines(ctx.guild.id)
        if not lines:
            await ctx.reply("No server protocols stored.")
            return

        text = "\n".join([f"{i+1}. {ln}" for i, ln in enumerate(lines)])
        await ctx.reply(f"**Server protocols for {ctx.guild.name}:**\n{text}")

    @commands.command(name="protocol_add")
    @commands.is_owner()
    async def protocol_add(self, ctx: commands.Context, *, line: str):
        """
        Add one protocol line for this server.
        Usage:
          !protocol_add <rule>
        """
        if not ctx.guild:
            await ctx.reply("No server context here (DM). Protocols are server-only.")
            return

        line = (line or "").strip()
        if not line:
            await ctx.reply("Give me an actual protocol line to add.")
            return

        self.store.add_server_protocol_line(ctx.guild.id, line)
        await ctx.reply(f"Added server protocol:\n- {line}")

    @commands.command(name="protocol_set")
    @commands.is_owner()
    async def protocol_set(self, ctx: commands.Context, *, lines_blob: str):
        """
        Replace server protocols entirely.
        Provide multiple lines separated by newlines.
        Usage:
          !protocol_set rule 1
          rule 2
          rule 3
        """
        if not ctx.guild:
            await ctx.reply("No server context here (DM). Protocols are server-only.")
            return

        raw = (lines_blob or "").strip()
        if not raw:
            await ctx.reply("Send protocol lines separated by newlines.")
            return

        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        self.store.set_server_protocol_lines(ctx.guild.id, lines)
        await ctx.reply(f"Replaced server protocols with {len(lines)} line(s).")

    @commands.command(name="protocol_clear")
    @commands.is_owner()
    async def protocol_clear(self, ctx: commands.Context):
        """
        Clear server protocols for this server.
        Usage:
          !protocol_clear
        """
        if not ctx.guild:
            await ctx.reply("No server context here (DM). Protocols are server-only.")
            return

        self.store.clear_server_protocols(ctx.guild.id)
        await ctx.reply("Cleared server protocols.")


async def setup(bot: commands.Bot):
    await bot.add_cog(MemoryTools(bot))

