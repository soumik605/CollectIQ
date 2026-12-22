import json
from pathlib import Path
from typing import Any

COLLECTIONS_DIR = Path(__file__).parent / "collections"


def collection_path(name: str) -> Path:
    return COLLECTIONS_DIR / f"{name}.json"


def load_collection(name: str) -> Any:
    return json.loads(collection_path(name).read_text(encoding="utf-8"))
