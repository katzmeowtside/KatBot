import random
from discord.ext import commands

# --------------------
# DATA
# --------------------

TAROT_CARDS = [
    "The Fool", "The Magician", "The High Priestess", "The Empress", "The Emperor",
    "The Hierophant", "The Lovers", "The Chariot", "Strength", "The Hermit",
    "Wheel of Fortune", "Justice", "The Hanged Man", "Death", "Temperance",
    "The Devil", "The Tower", "The Star", "The Moon", "The Sun",
    "Judgement", "The World"
]

YES_NO_ORACLE = [
    "Yes.", "No.", "Not yet.", "Unclear.", "Proceed with caution.",
    "The timing is off.", "You already know the answer.", "Ask again later."
]

SIGIL_ACTIONS = [
    "release control",
    "draw boundaries",
    "invite clarity",
    "protect energy",
    "ground the body",
    "call luck",
    "banish interference",
    "strengthen resolve"
]

GROUNDING_EXERCISES = [
    "Name 5 things you can see, 4 you can feel, 3 you can hear, 2 you can smell, 1 you can taste.",
    "Put your feet flat on the floor and take 10 slow breaths.",
    "Drink water. Slowly. Notice the temperature.",
    "Touch something solid and describe it in detail.",
    "Exhale longer than you inhale for one minute."
]

# --------------------
# COG
# --------------------

class Witchcraft(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def witchcraft(self, ctx):
        await ctx.send(
            "🜂 **Witchcraft Mode**\n"
            "Divination, reflection, and symbolic tools.\n"
            "Commands: `!ktarot`, `!kyesno`, `!ksigil`, `!kground`\n"
            "No prophecy. No authority. You keep agency."
        )

    @commands.command()
    async def tarot(self, ctx, *, question: str = None):
        card = random.choice(TAROT_CARDS)
        orientation = random.choice(["upright", "reversed"])

        response = f"🜂 **Tarot pull:** {card} ({orientation})\n"
        if question:
            response += f"**Question:** {question}\n"
        response += "Sit with the symbolism. What stands out immediately?"

        await ctx.send(response)

    @commands.command()
    async def yesno(self, ctx, *, question: str = None):
        answer = random.choice(YES_NO_ORACLE)

        response = "🜂 **Yes / No Oracle**\n"
        if question:
            response += f"**Question:** {question}\n"
        response += f"**Answer:** {answer}"

        await ctx.send(response)

    @commands.command()
    async def sigil(self, ctx, *, intent: str = None):
        action = random.choice(SIGIL_ACTIONS)

        response = "🜂 **Sigil Prompt**\n"
        if intent:
            response += f"**Intent:** {intent}\n"
        response += (
            f"**Focus:** {action}\n"
            "Write the intent without vowels, combine the remaining letters,\n"
            "simplify into a symbol, then release attachment to outcome."
        )

        await ctx.send(response)

    @commands.command()
    async def ground(self, ctx):
        exercise = random.choice(GROUNDING_EXERCISES)
        await ctx.send(f"🜂 **Grounding:** {exercise}")

# --------------------
# SETUP
# --------------------

async def setup(bot):
    await bot.add_cog(Witchcraft(bot))
