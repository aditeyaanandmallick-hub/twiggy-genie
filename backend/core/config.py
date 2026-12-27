import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATASET_DIR = BASE_DIR / "dataset"

# Vercel only allows writing inside /tmp
DB_DIR = Path("/tmp") if os.getenv("VERCEL") else BASE_DIR
DATABASE_URL = f"sqlite:///{(DB_DIR / 'twiggy_genie.db').as_posix()}"

APP_NAME = "Twiggy Genie"
APP_VERSION = "1.0.0"