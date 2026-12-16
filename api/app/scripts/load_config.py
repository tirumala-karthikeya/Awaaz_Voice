"""Load programme setup (programmes, views, indicators, templates) from YAML into the DB.

    python -m app.scripts.load_config
Safe to re-run: rows are updated in place; a template's version goes up when it changes.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from app.business_logic.flow_engine import FIELD_TYPES
from app.models import Programme, Template

SEED_DIR = Path(__file__).resolve().parents[1] / "seed"


def check_template(t: dict, programme_codes: set[str]) -> None:
    keys = [f["key"] for f in t["fields"]]
    assert len(keys) == len(set(keys)), f"{t['code']}: duplicate field keys"
    for p in t["programmes"]:
        assert p in programme_codes, f"{t['code']}: unknown programme {p}"
    for f in t["fields"]:
        assert f["type"] in FIELD_TYPES, f"{t['code']}.{f['key']}: unknown type {f['type']}"
        assert "en" in f.get("label", {}), f"{t['code']}.{f['key']}: needs an English label"
        if f["type"] in ("choice", "multi_choice"):
            assert f.get("options"), f"{t['code']}.{f['key']}: choice field without options"
        cond = f.get("show_if")
        if cond:
            assert cond["field"] in keys[: keys.index(f["key"])], f"{t['code']}.{f['key']}: show_if must refer to an earlier field"
    for r in t.get("flow", {}).get("rules", []):
        assert r["left"] in keys and r["right"] in keys, f"{t['code']}: rule refers to unknown field"


def load(db: Session, seed_dir: Path = SEED_DIR) -> dict:
    cfg = yaml.safe_load((seed_dir / "programmes.yaml").read_text(encoding="utf-8"))
    codes = set()
    for p in cfg["programmes"]:
        codes.add(p["code"])
        row = db.get(Programme, p["code"]) or Programme(code=p["code"])
        row.name, row.description = p["name"], p.get("description", "")
        row.sort_order, row.status = p.get("sort_order", 0), p.get("status", "active")
        row.views, row.indicators = p.get("views", []), p.get("indicators", [])
        db.add(row)
    db.flush()

    n_templates = 0
    for path in sorted((seed_dir / "templates").glob("*.yaml")):
        t = yaml.safe_load(path.read_text(encoding="utf-8"))
        check_template(t, codes)
        row = db.get(Template, t["code"])
        new = {"name": t["name"], "programmes": t["programmes"], "view": t["view"], "roles": t["roles"],
               "channels": t.get("channels", ["form"]), "fields": t["fields"], "flow": t.get("flow", {}),
               "description": t.get("description", "")}
        if row is None:
            row = Template(code=t["code"], version=t.get("version", 1), **new)
        elif any(getattr(row, k) != v for k, v in new.items()):
            for k, v in new.items():
                setattr(row, k, v)
            row.version += 1
        db.add(row)
        n_templates += 1
    db.commit()
    return {"programmes": len(codes), "templates": n_templates}


if __name__ == "__main__":
    from app.core.db import SessionLocal

    with SessionLocal() as db:
        print(load(db))
