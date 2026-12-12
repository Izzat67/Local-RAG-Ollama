"""Run every live check as alice and bob. Start the app first with: npm run dev"""

import subprocess
import sys
from pathlib import Path

import httpx

SCRIPTS = Path(__file__).resolve().parent
SERVICES = {
    "mock-okta": "http://localhost:9000/oauth2/default/v1/keys",
    "backend": "http://localhost:8000/api/health",
}


def main():
    for name, url in SERVICES.items():
        try:
            response = httpx.get(url, timeout=15).raise_for_status()
        except httpx.HTTPError:
            print(f"FAIL  {name} is not running. Start the app with: npm run dev")
            return 1
    if response.json()["status"] != "ok":
        print("FAIL  Ollama isn't ready. Run: uv run python scripts/check_ollama.py")
        return 1

    failed = []
    for script, *args in (["okta_smoke.py", "--quick"], ["backend_smoke.py"], ["api_smoke.py"]):
        print(f"\n== {script}", flush=True)
        if subprocess.run([sys.executable, SCRIPTS / script, *args]).returncode:
            failed.append(script)
    print(f"\nFAILED: {', '.join(failed)}" if failed else "\nAll end-to-end checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
