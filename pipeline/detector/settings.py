import os
import sys
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent.parent
ENV_FILE = PIPELINE / ".env"


def load_env():
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def get(key):
    load_env()
    value = os.environ.get(key, "")
    if not value:
        sys.exit(f"Set {key} in {ENV_FILE}")
    return value


def get_int(key):
    return int(get(key))


def get_list(key):
    return [v.strip() for v in get(key).split(",") if v.strip()]


def get_folder(key):
    path = (PIPELINE / get(key)).resolve()
    if not path.is_dir():
        sys.exit(f"{key} in {ENV_FILE} points to {path}, which is not a folder")
    return path
