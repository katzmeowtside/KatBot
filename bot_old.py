import os
import asyncio
import discord
import time
from discord.ext import commands, tasks
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
import sys

load_dotenv()

LOCK_FILE = "bot.lock"

if os.path.exists(LOCK_FILE):
    with open(LOCK_FILE, "r") as f:
        try:
            old_pid = int(f.read())
            os.kill(old_pid, 0)
            print(f"Another instance is already watching. PID: {old_pid}. Aborting.")
            sys.exit(1)
        except (OSError, ValueError):
            os.remove(LOCK_FILE)

with open(LOCK_FILE, "w") as f:
    f.write(str(os.getpid()))

load_dotenv()

# --- 1. UPDATED: Check for OpenAI Key instead of Groq ---
print("OPENAI KEY LOADED:", bool(os.getenv("OPENAI_API_KEY")))

# --- CONFIGURATION ---
WELCOME_CHANNEL_ID = 1454217169729487012
GUILD_ID_TO_MONITOR = 1454204272366325925

# --- SETUP ---
INTENTS = discord.Intents.default()
INTENTS.message_content = True
INTENTS.members = True

bot = commands.Bot(
    command_prefix=commands.when_mentioned_or("!k"),
    intents=INTENTS
)

spam_tracker = {}

# --- LOOPS (THE BOUNCER) ---
@tasks.loop(minutes=420)
async def kick_lurkers():
    guild = bot.get_guild(GUILD_ID_TO_MONITOR)

    if not guild:
        print(f"⚠️ Could not find server with ID {GUILD_ID_TO_MONITOR}. Check your ID.")
        return

    # The cutoff time is 24 hours ago
    threshold = datetime.now(timezone.utc) - timedelta(hours=24)

    for member in guild.members:
        if member.bot:
            continue

        # SAFETY CHECK 1: Ignore Administrators
        if member.guild_permissions.administrator:
            continue

        # SAFETY CHECK 2: Ignore anyone who has ANY role.
        # len(member.roles) > 1 means they have roles other than @everyone
        if len(member.roles) > 1:
            continue

        # If we are here, the user has NO roles and is not an admin.
        # Check if they joined more than 24 hours ago
        if member.joined_at and member.joined_at < threshold:
            try:
                await member.kick(reason="Lurked for 24h without verification.")
                print(f"🥾 Kicked {member.name} (No roles, >24h tenure).")
            except discord.Forbidden:
                print(f"❌ Tried to kick {member.name} but missed (Permission Error).")

# --- EVENTS ---
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")
    # Start the bouncer loop if it isn't running
    if not kick_lurkers.is_running():
        kick_lurkers.start()
        print("Kick Lurkers task started.")

@bot.event
async def on_message(message: discord.Message):
    # Ignore ourselves + other bots
    if message.author.bot:
        return

    # --- Anti-Spam Logic ---
    author_id = message.author.id
    current_time = time.time()

    if author_id not in spam_tracker:
        spam_tracker[author_id] = []

    # Keep timestamps only from the last 5 seconds
    spam_tracker[author_id] = [t for t in spam_tracker[author_id] if current_time - t < 5]
    spam_tracker[author_id].append(current_time)

    if len(spam_tracker[author_id]) > 5:
        try:
            await message.delete()
        except discord.Forbidden:
            pass
        await message.channel.send(
            f"{message.author.mention} You're typing faster than you're thinking. Slow down."
        )
        return

    # ✅ REQUIRED so commands + cogs work
    await bot.process_commands(message)

@bot.event
async def on_member_join(member):
    await asyncio.sleep(1)
    channel = member.guild.get_channel(WELCOME_CHANNEL_ID)

    # Leaving this exactly as you have it (your paste may look busted here, but you said it runs)
    if channel:
        await channel.send(
            f"Welcome to ** ●○〖U̷n̷s̷t̷a̷b̷l̷e̷ ̷D̷i̷f̷f̷u̷s̷i̷o̷n̷〗○● **{member.mention}.\n"
            "Read <#1454217418158243982> and react at <#1454217612899782719> to unlock the server.\n\n"
            "This server is for people who actually touch the tools instead of just talking about them.\n"
            "We post real outputs, real prompts, real mistakes, and the occasional accident that teaches you more than a perfect render ever could. No hype.\n\n"
            "KatBot (that's me!), the server owner’s AI, hangs out here too.\n"
            "To summon me in any channel, just mention me! <@KatBot#1991>\n\n"
            "There’s general chat, voice channels, and multiple Cat Spawn bot zones because chaos needs enrichment.\n\n"
            "If you’re into AI that mostly works, occasionally breaks in interesting ways, and a community that treats experimentation like practice instead  of magic... you're in the right place.\n"
            "Nothing is guaranteed. That’s the fun part."
        )

# --- MAIN EXECUTION ---
async def main():
    async with bot:
        # Load extensions
        # NOTE: Make sure ai_brain.py is inside a folder named 'cogs'
        try:
            await bot.load_extension("cogs.core")
        except Exception as e:
            print(f"⚠️ Could not load cogs.core: {e}")

        try:
            await bot.load_extension("cogs.witchcraft")
        except Exception as e:
            print(f"⚠️ Could not load cogs.witchcraft: {e}")

        try:
            await bot.load_extension("cogs.ai_brain")
            print("✅ Brain Loaded Successfully")
        except Exception as e:
            print(f"❌ CRITICAL: Could not load cogs.ai_brain: {e}")

        token = os.getenv("DISCORD_BOT_TOKEN")
        if not token:
            raise RuntimeError("DISCORD_TOKEN is not set in your environment.")

        await bot.start(token)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped.")
