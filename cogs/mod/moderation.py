import discord
from discord.ext import commands


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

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


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))

