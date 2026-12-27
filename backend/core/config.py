from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATASET_DIR = BASE_DIR / "dataset"
DATABASE_URL = f"sqlite:///{(BASE_DIR / 'twiggy_genie.db').as_posix()}"
APP_NAME = "Twiggy Genie"
APP_VERSION = "1.0.0"
