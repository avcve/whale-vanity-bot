import asyncio
from telegram import Message
from telegram.error import TelegramError

class ProgressMessage:
    def __init__(self, message: Message, base_text: str):
        self.message = message
        self.base_text = base_text
        self.is_running = False
        self.task = None
        # Crypto-themed moon phase spinner
        self.frames = ["🌕", "🌖", "🌗", "🌘", "🌑", "🌒", "🌓", "🌔"]
        
    async def _animate(self):
        idx = 0
        while self.is_running:
            frame = self.frames[idx % len(self.frames)]
            idx += 1
            text = f"{self.base_text} {frame}"
            try:
                await self.message.edit_text(text)
            except TelegramError as e:
                # Catch "Message is not modified" to prevent logs spanning
                if "Message is not modified" not in str(e):
                    pass
            await asyncio.sleep(1.5)
            
    def update_text(self, text: str):
        self.base_text = text

    def start(self):
        """Starts the background task to animate the telegram message."""
        self.is_running = True
        self.task = asyncio.create_task(self._animate())
        
    async def stop(self):
        """Stops the animation and cancels the background task."""
        self.is_running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
