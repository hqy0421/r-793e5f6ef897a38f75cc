"""Supplemental report and worksheet routes for the local studio."""

from http import HTTPStatus
import re

from graintrace.archive.dossiers import list_studies, lookup, remove_study, save_study, versions
from graintrace.archive.imports import export_tray, import_tray, read_tray
from graintrace.archive.notebook import CATEGORIES, clear_note, current_notes, save_note
from graintrace.color.reference_audit import audit_batch
from graintrace.inference import query_body
from graintrace.inference.briefing import study_report
from graintrace.inference.sensitivity import sensitivity
from graintrace.rounds.paperwork import report_csv, ticket_csv, ticket_sheet
from graintrace.rounds.paired_records import (
    inspect_paired_ticket,
    paired_index,
    paired_ticket_csv,
    paired_ticket_sheet,
)
from graintrace.rounds.records import elapsed_overview, inspect_ticket, lineup_index
from graintrace.rounds.study_sheet import study_sheet


STUDY = re.compile(r"/api/studies/([a-z0-9-]+)")
VERSIONS = re.compile(r"/api/studies/([a-z0-9-]+)/history")
REMOVE = re.compile(r"/api/studies/([a-z0-9-]+)/remove")
BATCH = re.compile(r"/api/batches/([a-z0-9-]+)/audit")
TICKET = re.compile(r"/api/tickets/([a-z0-9-]+)/brief")
PAIRED_TICKET = re.compile(r"/api/paired-tickets/([a-z0-9-]+)/brief")
TICKET_PAGE = re.compile(r"/exports/tickets/([a-z0-9-]+)\.(html|csv)")
PAIRED_PAGE = re.compile(r"/exports/paired-tickets/([a-z0-9-]+)\.(html|csv)")
STUDY_PRINT = re.compile(r"/exports/studies/([a-z0-9-]+)\.(html|csv)")
BATCH_FILE = re.compile(r"/exports/batches/([a-z0-9-]+)\.csv")


class StudioRoutes:
    def __init__(self, store):
        self.store = store

    def get(self, path):
        handlers = [
            (STUDY, self.study),
            (VERSIONS, self.versions),
            (BATCH, self.audit),
            (TICKET, self.ticket),
            (PAIRED_TICKET, self.paired_ticket),
            (TICKET_PAGE, self.print_ticket),
            (PAIRED_PAGE, self.print_paired_ticket),
            (STUDY_PRINT, self.print_study),
            (BATCH_FILE, self.batch_file),
        ]
        for rule, handler in handlers:
            found = rule.fullmatch(path)
            if found:
                return handler(*found.groups())
        if path == "/api/studies":
            with self.store.transaction() as db:
                return list_studies(db)
        if path == "/api/ticket-index":
            with self.store.transaction() as db:
                return lineup_index(self.store.tickets(db))
        if path == "/api/paired-ticket-index":
            with self.store.transaction() as db:
                return paired_index(self.store.tickets(db))
        if path == "/api/ticket-overview":
            with self.store.transaction() as db:
                return elapsed_overview(self.store.tickets(db), self.store.batches(db))
        if path == "/api/notebook":
            with self.store.transaction() as db:
                return {"categories": CATEGORIES, "notes": current_notes(db),
                        "batches": self.store.batches(db), "readings": self.store.history(db)}
        return None

    def post(self, path, body):
        if path in ("/api/notebook", "/api/notebook/remove"):
            with self.store.transaction(write=True) as db:
                operation = save_note if path == "/api/notebook" else clear_note
                return HTTPStatus.OK, operation(db, body)
        if path == "/api/read-tray":
            return HTTPStatus.OK, read_tray(body.get("csv"))
        if path == "/api/report":
            with self.store.transaction() as db:
                return HTTPStatus.OK, study_report(self.store.history(db), body)
        if path == "/api/sensitivity":
            with self.store.transaction() as db:
                return HTTPStatus.OK, sensitivity(self.store.history(db), body)
        if path == "/api/studies":
            query = query_body(body.get("query"))
            with self.store.transaction(write=True) as db:
                return HTTPStatus.OK, save_study(db, body, query)
        if path == "/api/import-tray":
            with self.store.transaction(write=True) as db:
                return HTTPStatus.CREATED, import_tray(
                    self.store, db, body.get("code"), body.get("label"), body.get("csv"),
                )
        target = REMOVE.fullmatch(path)
        if target:
            with self.store.transaction(write=True) as db:
                return HTTPStatus.OK, remove_study(db, target[1], body.get("revision"))
        return None

    def study(self, code):
        with self.store.transaction() as db:
            return lookup(db, code)

    def versions(self, code):
        with self.store.transaction() as db:
            return versions(db, code)

    def audit(self, code):
        with self.store.transaction() as db:
            return audit_batch(self.store.batches(db), self.store.batch_history(db, code), code)

    def ticket(self, code):
        with self.store.transaction() as db:
            return inspect_ticket(self.store, db, code)

    def paired_ticket(self, code):
        with self.store.transaction() as db:
            return inspect_paired_ticket(self.store, db, code)

    def batch_file(self, code):
        with self.store.transaction() as db:
            return export_tray(self.store, db, code), "text/csv; charset=utf-8"

    def print_ticket(self, code, kind):
        report = self.ticket(code)
        if kind == "html":
            return (ticket_sheet(report), "text/html; charset=utf-8")
        return (ticket_csv(report), "text/csv; charset=utf-8")

    def print_paired_ticket(self, code, kind):
        report = self.paired_ticket(code)
        if kind == "html":
            return (paired_ticket_sheet(report), "text/html; charset=utf-8")
        return (paired_ticket_csv(report), "text/csv; charset=utf-8")

    def print_study(self, code, kind):
        with self.store.transaction() as db:
            study = lookup(db, code)
            report = study_report(self.store.history(db), study["query"])
        if kind == "html":
            return (study_sheet(study, report), "text/html; charset=utf-8")
        return (report_csv(report), "text/csv; charset=utf-8")
