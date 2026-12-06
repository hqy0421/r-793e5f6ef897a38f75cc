"""Studio annotations attached to an archived tile or reference reading."""

from graintrace.archive import Conflict, SLOTS, choice, identifier, object_body
from graintrace.archive.dossiers import note_text, timestamp


SCHEMA = """
CREATE TABLE IF NOT EXISTS archive_notes (
    batch TEXT NOT NULL,
    slot TEXT NOT NULL,
    author TEXT NOT NULL,
    category TEXT NOT NULL,
    message TEXT NOT NULL,
    updated TEXT NOT NULL,
    revision INTEGER NOT NULL,
    PRIMARY KEY (batch, slot),
    FOREIGN KEY (batch, slot) REFERENCES observations (batch, slot)
)
"""
CATEGORIES = ("appearance", "surface", "capture", "handling")


def install(db):
    db.execute(SCHEMA)


def current_notes(db, batch=""):
    if batch:
        identifier(batch)
        records = db.execute("SELECT * FROM archive_notes WHERE batch = ? ORDER BY slot", (batch,))
    else:
        records = db.execute("SELECT * FROM archive_notes ORDER BY batch, slot")
    return [dict(record) for record in records]


def reading(db, batch, slot):
    found = db.execute(
        "SELECT 1 FROM observations WHERE batch = ? AND slot = ?", (batch, slot)
    ).fetchone()
    if not found:
        raise LookupError("This reading does not exist.")
    old = db.execute("SELECT * FROM archive_notes WHERE batch = ? AND slot = ?", (batch, slot)).fetchone()
    return dict(old) if old else None


def check_revision(old, revision):
    if not old:
        if revision is not None:
            raise Conflict("No note remains for this reading. Refresh the notebook.")
    elif type(revision) is not int or old["revision"] != revision:
        raise Conflict("Another edit changed this note. Refresh the notebook before saving.")


def save_note(db, body):
    object_body(body)
    batch = identifier(body.get("batch"))
    slot = choice(body.get("slot"), SLOTS, "slot")
    old = reading(db, batch, slot)
    check_revision(old, body.get("revision"))
    author = note_text(body.get("author"), "Author", 72)
    note = note_text(body.get("message"), "Observation note", 300)
    if not (author and note):
        raise ValueError("Enter both a name and a note for the reading.")
    category = choice(body.get("category"), CATEGORIES, "note category")
    updated = timestamp()
    revision = old["revision"] + 1 if old else 1
    db.execute(
        """
        INSERT INTO archive_notes (batch, slot, author, category, message, updated, revision)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (batch, slot) DO UPDATE SET author = excluded.author, category = excluded.category,
             message = excluded.message, updated = excluded.updated, revision = excluded.revision
        """,
        (batch, slot, author, category, note, updated, revision),
    )
    return reading(db, batch, slot)


def clear_note(db, body):
    batch = identifier(body.get("batch"))
    slot = choice(body.get("slot"), SLOTS, "slot")
    old = reading(db, batch, slot)
    check_revision(old, body.get("revision"))
    db.execute("DELETE FROM archive_notes WHERE batch = ? AND slot = ?", (batch, slot))
    return {"batch": batch, "slot": slot, "removed": old is not None}
