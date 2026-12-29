"""Write the OpenAPI spec for the frontend/AiMl teams: python scripts/export_openapi.py [out.json]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "openapi.json")
spec = create_app(Settings(db_path=":memory:", autostart=False)).openapi()
out.write_text(json.dumps(spec, indent=2), encoding="utf-8")
print(f"wrote {out} ({len(spec['paths'])} paths)")
