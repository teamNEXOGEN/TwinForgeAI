"""Export OpenAPI JSON specification from a running server or docs/openapi.json."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Export OpenAPI schema to docs/openapi.json.")
    parser.add_argument("--url", default="http://127.0.0.1:8000/openapi.json")
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "openapi.json")
    args = parser.parse_args()

    try:
        with urllib.request.urlopen(args.url, timeout=5) as resp:
            schema = json.loads(resp.read().decode("utf-8"))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(schema, indent=2), encoding="utf-8")
        print(f"Exported live OpenAPI schema to {args.out}")
    except Exception:
        if args.out.exists() and args.out.stat().st_size > 0:
            schema = json.loads(args.out.read_text(encoding="utf-8"))
            print(f"Server offline; verified existing {args.out} ({len(schema.get('paths', {}))} paths).")
        else:
            raise


if __name__ == "__main__":
    main()
