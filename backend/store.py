"""Local catalog. Public IDs are random, never user-supplied paths."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from uuid import uuid4
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine, text, URL, Table, Column, String, JSON, MetaData, select
from sqlalchemy.dialects.sqlite import insert

from .models import ROOT

DATA = Path(os.environ.get("LVS_DATA", ROOT / "data")).resolve()
for k in ["audio", "voices", "exports", "recordings", "projects", "history", "temp"]:
    (DATA / k).mkdir(parents=True, exist_ok=True)
db = create_engine(URL.create("sqlite", database=str(DATA / "studio.sqlite3")),
                   connect_args={"timeout": 15, "check_same_thread": False})
schema = MetaData()
catalog = Table("catalog", schema, Column("kind", String, primary_key=True),
                Column("id", String, primary_key=True), Column("doc", JSON, nullable=False))
schema.create_all(db)
with db.begin() as conn:
    conn.execute(text("PRAGMA journal_mode=WAL"))


def uid():
    return uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat()


def put(kind, doc):
    json.dumps(doc, allow_nan=False, ensure_ascii=False).encode("utf-8")
    stmt = insert(catalog).values(kind=kind, id=doc["id"], doc=doc)
    with db.begin() as conn:
        conn.execute(stmt.on_conflict_do_update(index_elements=["kind", "id"], set_={"doc": doc}))
    return doc


def fetch(kind, key, required=True):
    with db.connect() as conn:
        result = conn.scalar(select(catalog.c.doc).where(catalog.c.kind == kind, catalog.c.id == key))
    if result is None and required:
        raise HTTPException(404, "Elemento non trovato")
    return result


def items(kind):
    with db.connect() as conn:
        return list(conn.scalars(select(catalog.c.doc).where(catalog.c.kind == kind).order_by(text("rowid desc"))))


def remove(kind, key):
    doc = fetch(kind, key)
    with db.begin() as conn:
        conn.execute(catalog.delete().where(catalog.c.kind == kind, catalog.c.id == key))
    return doc


def wav(kind, key):
    obj = fetch(kind, key)
    return DATA / kind / (obj["id"] + ".wav")
