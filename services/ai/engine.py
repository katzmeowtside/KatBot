import base64
from io import BytesIO
from typing import Optional, List, Dict, Any

import discord
from openai import AsyncOpenAI


class AIEngine:
    """
    Pure AI engine.
    No Discord commands.
    No listeners.
    No permissions.
    Just generation.
    """

    def __init__(
        self,
        openai_client: AsyncOpenAI,
        text_model: str,
        image_model: str,
        max_completion_tokens: int = 1500,
        temperature: float = 1.0,
    ):
        self.client = openai_client
        self.text_model = text_model
        self.image_model = image_model
        self.max_tokens = max_completion_tokens
        self.temperature = temperature

    # =========================================================
    # TEXT GENERATION
    # =========================================================

    async def generate_chat(
        self,
        messages: List[Dict[str, Any]],
    ) -> str:
        """
        messages = [
            {"role": "system", "content": "..."},
            {"role": "user", "content": "..."},
            ...
        ]
        """

        response = await self.client.chat.completions.create(
            model=self.text_model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

        return response.choices[0].message.content

    # =========================================================
    # IMAGE GENERATION
    # =========================================================

    async def generate_image_file(
        self,
        prompt: str,
        size: str = "1024x1024",
        filename: str = "katbot.png",
    ) -> discord.File:
        """
        Generates an image and returns a discord.File.
        """

        result = await self.client.images.generate(
            model=self.image_model,
            prompt=prompt,
            size=size,
            n=1,
        )

        image_base64 = result.data[0].b64_json
        image_bytes = base64.b64decode(image_base64)

        return discord.File(BytesIO(image_bytes), filename)

    # =========================================================
    # IMAGE EDITING
    # =========================================================

    async def edit_image_file(
        self,
        image_bytes: bytes,
        prompt: str,
        filename: str = "katbot_edit.png",
    ) -> discord.File:
        """
        Edits an image and returns a discord.File.
        """

        result = await self.client.images.edit(
            model=self.image_model,
            image=image_bytes,
            prompt=prompt,
            n=1,
            size="auto",
        )

        image_base64 = result.data[0].b64_json
        out = base64.b64decode(image_base64)

        return discord.File(BytesIO(out), filename)

