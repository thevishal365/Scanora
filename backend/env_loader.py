import os
from pathlib import Path

from dotenv import load_dotenv

# backend/env_loader.py -> project root C:\Project\Scanora
ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"


def load_scanora_env() -> None:
    if os.getenv("SCANORA_ENV", "").strip().lower() not in {"production", "test"}:
        load_dotenv(ENV_PATH, override=False)
