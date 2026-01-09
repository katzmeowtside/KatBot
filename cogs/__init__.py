class Core(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.usage_lock = asyncio.Lock()
        self.usage_store = UsageStore(USAGE_FILE)
        self.inspire_gen = InspirePromptGen(state_path=os.path.join("data", "inspire", "state.json"))

