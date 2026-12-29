import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
FRONTEND = ROOT / "frontend"
SQL_DIR = BACKEND / "database" / "sql"
KNOWLEDGE_DIR = BACKEND / "knowledge_base"

load_dotenv(ROOT / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://repair:repair@127.0.0.1:55432/repair")
MONGO_URI = os.getenv("MONGO_URI", "mongodb://127.0.0.1:57017")
MONGO_DB = os.getenv("MONGO_DB", "repair")
MODEL = "qwen2.5:3b"
REPLY_MODEL = "qwen2.5:0.5b"
WINDOWS = {"morning": "9 to 11 AM", "midday": "11 AM to 1 PM",
           "afternoon": "2 to 4 PM", "evening": "5 to 7 PM"}


def model_enabled():
    return os.getenv("USE_MODEL", "true").lower() == "true"


def tracing_enabled():
    return os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
