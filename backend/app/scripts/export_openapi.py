"""Export FastAPI OpenAPI 3.1 schema to backend/openapi.json for frontend codegen."""

from __future__ import annotations

import json
from pathlib import Path

from app.main import app


def export_openapi(output_path: Path | None = None) -> Path:
    """Write the FastAPI OpenAPI JSON schema to disk."""
    target = output_path or (Path(__file__).resolve().parents[2] / "openapi.json")
    schema = app.openapi()
    target.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    written = export_openapi()
    print(f"Exported OpenAPI schema to {written}")
