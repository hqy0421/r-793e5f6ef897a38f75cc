"""Authoritative batch, observation and issued ticket storage."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import sqlite3

ZONES = ("A", "B", "C")
SLOTS = tuple(f"{zone}{column}" for zone in ZONES for column in (1, 2, 3))
LAYERS = ("veil", "field", "veil>field", "field>veil")


def object_body(value):
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object.")
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", value):
        raise ValueError("Use a batch or ticket code of up to 32 lowercase letters, digits or dashes.")
    return value


def label(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
        raise ValueError("Enter a label of 1–80 characters.")
    return value.strip()


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Expected an integer from {minimum} to {maximum}.")
    return value


def choice(value, choices, field):
    if value not in choices:
        raise ValueError(f"Invalid {field}.")
    return value


def vector(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("A reading needs three numeric components.")
    for component in value:
        if type(component) not in (int, float) or not -150 <= component <= 150:
            raise ValueError("Reading components must be finite and between -150 and 150.")
    if not 0 <= value[0] <= 100:
        raise ValueError("Lightness must be between 0 and 100.")
    return [float(component) for component in value]


def setting(record):
    return {
        "step": integer(record.get("step"), 0, 12),
        "band": integer(record.get("band"), 0, 6),
        "layer": choice(record.get("layer"), LAYERS, "layer order"),
    }


def observation(record):
    object_body(record)
    slot = choice(record.get("slot"), SLOTS, "slot")
    kind = choice(record.get("kind"), ("control", "tile"), "observation kind")
    reading = {"slot": slot, "kind": kind, "color": vector(record.get("color"))}
    if kind == "tile":
        reading.update(setting(record))
    return reading


SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
    code TEXT PRIMARY KEY,
    label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    batch TEXT NOT NULL REFERENCES batches(code),
    slot TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (batch, slot)
);
CREATE TABLE IF NOT EXISTS tickets (
    code TEXT PRIMARY KEY,
    payload TEXT NOT NULL,
    result_batch TEXT UNIQUE REFERENCES batches(code)
);
"""


class Conflict(ValueError):
    """A valid action conflicts with the state of the archive."""


class Store:
    def __init__(self, path):
        from graintrace.archive.dossiers import install as install_dossiers
        from graintrace.archive.notebook import install as install_notes

        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction(write=True) as db:
            for statement in SCHEMA.strip().split(";"):
                if statement.strip():
                    db.execute(statement)
            install_dossiers(db)
            install_notes(db)

    @contextmanager
    def transaction(self, write=False):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def add_batch(self, db, code, name):
        code, name = identifier(code), label(name)
        if db.execute("SELECT 1 FROM batches WHERE code = ?", (code,)).fetchone():
            raise Conflict("That batch code already exists.")
        db.execute("INSERT INTO batches VALUES (?, ?)", (code, name))

    def add_observation(self, db, batch, record):
        identifier(batch)
        value = observation(record)
        if not db.execute("SELECT 1 FROM batches WHERE code = ?", (batch,)).fetchone():
            raise LookupError("Batch not found.")
        if db.execute(
            "SELECT 1 FROM observations WHERE batch = ? AND slot = ?", (batch, value["slot"])
        ).fetchone():
            raise Conflict("That batch already has a reading in this slot.")
        db.execute("INSERT INTO observations VALUES (?, ?, ?)", (batch, value["slot"], json.dumps(value)))
        return self.decorate(batch, value)

    @staticmethod
    def decorate(batch, value):
        return dict(value, batch=batch, id=f"{batch}:{value['slot']}", zone=value["slot"][0])

    def history(self, db):
        rows = db.execute("SELECT batch, payload FROM observations ORDER BY batch, slot")
        return [self.decorate(row["batch"], json.loads(row["payload"])) for row in rows]

    def batch_history(self, db, code):
        identifier(code)
        rows = db.execute(
            "SELECT payload FROM observations WHERE batch = ? ORDER BY slot",
            (code,),
        )
        return [self.decorate(code, json.loads(row["payload"])) for row in rows]

    def batches(self, db):
        rows = db.execute("""
            SELECT b.code, b.label, COUNT(o.slot) AS count
            FROM batches b LEFT JOIN observations o ON o.batch = b.code
            GROUP BY b.code, b.label ORDER BY b.code
        """)
        return [dict(row) for row in rows]

    def issue(self, db, code, plan):
        code = identifier(code)
        if db.execute("SELECT 1 FROM tickets WHERE code = ?", (code,)).fetchone():
            raise Conflict("That ticket code already exists.")
        db.execute("INSERT INTO tickets VALUES (?, ?, NULL)", (code, json.dumps(plan)))
        return dict(plan, code=code, result_batch=None)

    def ticket(self, db, code):
        identifier(code)
        row = db.execute("SELECT * FROM tickets WHERE code = ?", (code,)).fetchone()
        if row is None:
            raise LookupError("Ticket not found.")
        return self.ticket_row(row)

    @staticmethod
    def ticket_row(row):
        return dict(json.loads(row["payload"]), code=row["code"], result_batch=row["result_batch"])

    def tickets(self, db):
        return [self.ticket_row(row) for row in db.execute("SELECT * FROM tickets ORDER BY code")]

    def close_ticket(self, db, code, batch):
        db.execute("UPDATE tickets SET result_batch = ? WHERE code = ?", (batch, code))

    def seed(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        with self.transaction(write=True) as db:
            if db.execute("SELECT 1 FROM batches LIMIT 1").fetchone():
                return
            for batch in data:
                self.add_batch(db, batch["code"], batch["label"])
                for record in batch["readings"]:
                    self.add_observation(db, batch["code"], record)
