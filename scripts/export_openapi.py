#!/usr/bin/env python3
"""Write docs/openapi.json from the live FastAPI app (no server needed)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402


def main() -> int:
    schema = app.openapi()
    out = ROOT / "docs" / "openapi.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths = sorted(schema["paths"].keys())
    print("paths:", len(paths))
    for p in paths:
        print("  " + p)
    print("wrote", out.name, len(out.read_text(encoding="utf-8")), "bytes")
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
