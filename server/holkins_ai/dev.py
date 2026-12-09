import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi.staticfiles import StaticFiles

from .app import create_app
from .config import Settings


def development_app():
    root = Path(__file__).resolve().parents[2]
    load_dotenv(root / os.getenv("ASSISTANT_ENV_FILE", ".env.assistant"))
    load_dotenv(root / ".env.langfuse")
    settings = Settings.from_env()
    if settings.secure_cookies:
        raise ValueError("Use an environment initialized with init-env --development")
    app = create_app(settings)
    app.mount("/", StaticFiles(directory=root / "dist", html=True))
    return app


if __name__ == "__main__":
    uvicorn.run(development_app(), host="127.0.0.1", port=4173, access_log=False)
