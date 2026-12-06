"""Persistent named studies for the workshop's synthetic color archive."""

from datetime import datetime, timezone
import json
import sqlite3

from graintrace.archive import Conflict, identifier, label, object_body


SCHEMA = """
CREATE TABLE IF NOT EXISTS dossiers (
    code TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    editor TEXT NOT NULL,
    query TEXT NOT NULL,
    purpose TEXT NOT NULL,
    updated TEXT NOT NULL,
    revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS dossier_log (
    dossier TEXT NOT NULL REFERENCES dossiers(code) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (dossier, revision)
);
"""


def install(db):
    for command in SCHEMA.strip().split(";"):
        if command.strip():
            db.execute(command)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def note_text(value, name, limit=320):
    if not isinstance(value, str) or len(value.strip()) > limit or any(ord(ch) < 32 for ch in value.strip()):
        raise ValueError(f"{name} must be a single line of at most {limit} characters.")
    return value.strip()


def hydrate(row):
    result = dict(row)
    result["query"] = json.loads(result["query"])
    return result


def list_studies(db):
    return [hydrate(row) for row in db.execute("SELECT * FROM dossiers ORDER BY updated DESC, code")]


def lookup(db, code):
    identifier(code)
    row = db.execute("SELECT * FROM dossiers WHERE code = ?", (code,)).fetchone()
    if row is None:
        raise LookupError("Study not found.")
    return hydrate(row)


def versions(db, code):
    lookup(db, code)
    rows = db.execute("SELECT payload FROM dossier_log WHERE dossier = ? ORDER BY revision DESC", (code,))
    return [json.loads(row["payload"]) for row in rows]


def pack(body, query):
    object_body(body)
    return {
        "code": identifier(body.get("code")),
        "title": label(body.get("title")),
        "editor": label(body.get("editor")),
        "purpose": note_text(body.get("purpose", ""), "Purpose"),
        "query": query,
        "updated": timestamp(),
    }


def write_version(db, item):
    db.execute(
        "INSERT INTO dossier_log (dossier, revision, payload) VALUES (?, ?, ?)",
        (item["code"], item["revision"], json.dumps(item, ensure_ascii=False, allow_nan=False)),
    )


def save_study(db, body, query):
    item = pack(body, query)
    code = item["code"]
    raw = json.dumps(query, ensure_ascii=False, allow_nan=False)
    before = db.execute("SELECT revision FROM dossiers WHERE code = ?", (code,)).fetchone()
    expected = body.get("revision")
    if before is None:
        if expected is not None:
            raise Conflict("This study was removed. Choose a new code or refresh the list.")
        if db.execute("SELECT COUNT(*) FROM dossiers").fetchone()[0] >= 64:
            raise Conflict("Remove an unused study before creating another.")
        item["revision"] = 1
        db.execute(
            "INSERT INTO dossiers VALUES (?, ?, ?, ?, ?, ?, ?)",
            (code, item["title"], item["editor"], raw, item["purpose"], item["updated"], item["revision"]),
        )
    else:
        if type(expected) is not int or expected != before["revision"]:
            raise Conflict("Another edit changed this study. Reload its current description first.")
        if expected >= 50:
            raise Conflict("There are 50 versions of this study. Use a new study code for further revisions.")
        item["revision"] = expected + 1
        db.execute(
            "UPDATE dossiers SET title = ?, editor = ?, query = ?, purpose = ?, updated = ?, revision = ? WHERE code = ?",
            (item["title"], item["editor"], raw, item["purpose"], item["updated"], item["revision"], code),
        )
    write_version(db, item)
    return item


def remove_study(db, code, revision):
    current = lookup(db, code)
    if type(revision) is not int or current["revision"] != revision:
        raise Conflict("Open the current study before removing it.")
    try:
        db.execute("DELETE FROM dossiers WHERE code = ?", (code,))
    except sqlite3.IntegrityError as error:
        raise Conflict("This study is still referenced.") from error
    return {"code": code, "removed": True}
