import os
from discord.ext import commands

from services.inspire.prompt_gen import InspirePromptGen


class OwnerTools(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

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
        """
        Reloads all extensions the bot currently has loaded.
        Much safer than hard-coding a list that you forget to update.
        """
        failed = []
        loaded = list(getattr(self.bot, "extensions", {}).keys())

        for ext in loaded:
            try:
                await self.bot.reload_extension(ext)
            except Exception as e:
                failed.append(f"{ext}: {type(e).__name__}: {e}")

        if failed:
            await ctx.send("Reloaded with failures:\n" + "\n".join(failed))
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
    async def usage_reset(self, ctx: commands.Context, member):
        """
        Owner-only: resets a user's paywall counters in usage.json.
        Delegates to the Core cog's usage_store so storage stays centralized.
        """
        core = self.bot.get_cog("Core")
        if not core or not hasattr(core, "usage_store"):
            await ctx.reply("Core usage store not loaded. Can't reset usage. 💀")
            return

        try:
            # this assumes your UsageStore supports these operations
            await core.usage_store.reset_user(member.id)
            await ctx.reply(f"Reset paywall counters for {member.mention}.")
        except AttributeError:
            # fallback if UsageStore doesn't have reset_user yet
            try:
                data = core.usage_store._load()
                users = data.setdefault("users", {})
                key = str(member.id)
                u = users.get(key, {})
                u["mid_uses_4_6"] = 0
                u["high_uses_7_10"] = 0
                users[key] = u
                core.usage_store._save(data)
                await ctx.reply(f"Reset paywall counters for {member.mention}.")
            except Exception as e:
                await ctx.reply(f"Reset failed: `{type(e).__name__}: {e}`")

    @commands.command(name="inspire_reset")
    @commands.is_owner()
    async def inspire_reset(self, ctx: commands.Context):
        """
        Resets Inspire state directly (owner-only), without needing Core.
        """
        gen = InspirePromptGen(state_path=os.path.join("data", "inspire", "state.json"))
        gen.reset()
        await ctx.reply("Inspire prompt memory wiped. Fresh chaos. 🧼✨")


async def setup(bot: commands.Bot):
    await bot.add_cog(OwnerTools(bot))

