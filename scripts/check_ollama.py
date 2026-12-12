"""Check that Ollama is running and the models the app needs are pulled."""

import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_env_file(path):
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    pairs = (line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    return {key.strip(): value.strip() for key, value in pairs}


def main():
    config = {**read_env_file(ROOT / "backend" / ".env"), **os.environ}
    url = config.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    wanted = [
        config.get("OLLAMA_MODEL", "llama3.2:3b"),
        config.get("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
    ]

    try:
        with urllib.request.urlopen(f"{url}/api/tags", timeout=5) as response:
            pulled = {model["name"] for model in json.load(response)["models"]}
    except OSError as error:
        print(f"FAIL  Ollama is not reachable at {url}: {error}")
        return 1

    missing = 0
    for name in wanted:
        # Ollama lists an untagged model as "name:latest".
        full_name = name if ":" in name else f"{name}:latest"
        if full_name in pulled:
            print(f"OK    {name}")
        else:
            missing += 1
            print(f"FAIL  {name} is not pulled. Run: ollama pull {name}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
