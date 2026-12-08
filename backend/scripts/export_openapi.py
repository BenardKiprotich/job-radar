"""Writes the live OpenAPI schema to docs/openapi.json.

Run with: uv run python scripts/export_openapi.py   (or `make docs`)
"""

import json
from pathlib import Path
from typing import Any

from job_radar.config.settings import Settings
from job_radar.main import create_app

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "openapi.json"


def build_schema() -> dict[str, Any]:
    # Defaults are fine: the schema does not depend on environment settings.
    app = create_app(Settings(log_dir=ROOT / "logs"))
    return app.openapi()


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(build_schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"wrote {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
