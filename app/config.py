import os
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def positive(key, default):
    value = int(os.getenv(key, default))
    if value <= 0:
        raise ValueError(f"{key} 必须为正整数")
    return value


def medicine_directory():
    return Path(os.getenv("MEDICINE_DIR", ROOT / "data/guidelines/Medicine"))
