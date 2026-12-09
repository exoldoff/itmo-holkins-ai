"""Local browser fixture. Synthetic responses only; no external network calls."""
import json
import re
from contextlib import asynccontextmanager
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi.staticfiles import StaticFiles

from holkins_ai.app import create_app
from holkins_ai.config import Settings
from holkins_ai.providers import Completion, OpenRouter
from holkins_ai.security import password_hash


class BrowserProvider(OpenRouter):
    async def complete(self, payload):
        text = re.sub(r"^\[message_id=\d+\] ", "", payload["messages"][-1]["content"])
        state = json.loads(payload["messages"][1]["content"])
        task = "заявк" in text.lower() or "магазин" in text.lower()
        clear = text == "Очисти черновик"
        description = json.loads(payload["messages"][2]["content"].split(": ", 1)[1])
        return Completion(json.dumps({
            "reply": "Черновик очищен." if clear else "Можно собирать обращения из переписок в одном месте и показывать, какие ещё ждут ответа." if task else "В Holkins мы разрабатываем ИИ-агентов и автоматизируем работу с заявками и документами.",
            "action": "review" if task and not state["offer_cooldown"] else "answer",
            "description": "" if clear else "Добрый день! Хотим собирать заявки из мессенджеров в одном месте. Помогите подобрать решение для этой задачи." if task else description,
            "clear_description": clear,
            "source_ids": ["services"],
        }), cost=10)


def browser_app():
    root = Path(__file__).resolve().parents[2]
    temporary = tempfile.TemporaryDirectory(prefix="holkins-browser-")
    settings = Settings(database=Path(temporary.name) / "test.sqlite3", encryption_key=Fernet.generate_key().decode(), admin_password_hash=password_hash("browser-fixture-only"), public_url="http://127.0.0.1:4187", origins=("http://127.0.0.1:4187",), secure_cookies=False, workers_enabled=False)
    app = create_app(settings, provider_factory=BrowserProvider)
    lifespan = app.router.lifespan_context
    @asynccontextmanager
    async def cleanup(app):
        try:
            async with lifespan(app):
                yield
        finally:
            temporary.cleanup()
    app.router.lifespan_context = cleanup
    app.mount("/", StaticFiles(directory=root / "dist", html=True))
    return app
