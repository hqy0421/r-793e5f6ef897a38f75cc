"""HTTP contracts and the built-in browser entry point."""

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from graintrace.archive import Conflict, LAYERS, SLOTS, ZONES, Store, object_body
from graintrace.color import REFERENCE
from graintrace.inference import evaluate
from graintrace.inference.paired import evaluate_pair
from graintrace.http.studio import StudioRoutes
from graintrace.rounds import preview, receive
from graintrace.rounds.paired_rounds import paired_preview

ROOT = Path(__file__).resolve().parents[2]
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/workshop.css": ("workshop.css", "text/css; charset=utf-8"),
    **{f"/studio/{name}.js": (f"studio/{name}.js", "text/javascript; charset=utf-8")
       for name in ("desk", "widgets", "archive", "dossiers", "analysis", "tickets", "notebook",
                    "coverage", "sensitivity", "paired")},
}
BATCH_READINGS = re.compile(r"/api/batches/([a-z0-9-]+)/readings")
TICKET_RESULTS = re.compile(r"/api/tickets/([a-z0-9-]+)/results")


class Workbench:
    def __init__(self, store):
        self.store = store
        self.studio = StudioRoutes(store)

    def overview(self):
        with self.store.transaction() as db:
            return {
                "layers": LAYERS,
                "zones": ZONES,
                "slots": SLOTS,
                "reference": REFERENCE,
                "batches": self.store.batches(db),
                "history": self.store.history(db),
                "tickets": self.store.tickets(db),
            }

    def post(self, path, body):
        extra = self.studio.post(path, body)
        if extra is not None:
            return extra
        if path == "/api/compare":
            with self.store.transaction() as db:
                return HTTPStatus.OK, evaluate(self.store.history(db), body)
        if path == "/api/paired-compare":
            with self.store.transaction() as db:
                return HTTPStatus.OK, evaluate_pair(self.store.history(db), body)
        if path == "/api/preview":
            with self.store.transaction() as db:
                evaluated = evaluate(self.store.history(db), body.get("query"))
                return HTTPStatus.OK, preview(evaluated, body.get("candidate"), body.get("budget"))
        if path == "/api/paired-preview":
            with self.store.transaction() as db:
                evaluated = evaluate_pair(self.store.history(db), body.get("query"))
                return HTTPStatus.OK, paired_preview(
                    evaluated,
                    {"candidate": body.get("candidate"), "exclusive": body.get("exclusive"),
                     "budget": body.get("budget")},
                )

        with self.store.transaction(write=True) as db:
            if path == "/api/batches":
                self.store.add_batch(db, body.get("code"), body.get("label"))
                return HTTPStatus.CREATED, {"code": body["code"]}
            readings = BATCH_READINGS.fullmatch(path)
            if readings:
                batch = readings[1]
                if any(ticket["result_batch"] == batch for ticket in self.store.tickets(db)):
                    raise Conflict("Use a separate batch for observations outside an issued ticket.")
                return HTTPStatus.CREATED, self.store.add_observation(db, batch, body)
            if path == "/api/tickets":
                if body.get("mode") == "paired":
                    evaluated = evaluate_pair(self.store.history(db), body.get("query"))
                    plan = paired_preview(
                        evaluated,
                        {"candidate": body.get("candidate"), "exclusive": body.get("exclusive"),
                         "budget": body.get("budget")},
                    )
                else:
                    evaluated = evaluate(self.store.history(db), body.get("query"))
                    plan = preview(evaluated, body.get("candidate"), body.get("budget"))
                if plan["fingerprint"] != body.get("fingerprint"):
                    raise Conflict("The preview changed. Make a new preview before issuing it.")
                return HTTPStatus.CREATED, self.store.issue(db, body.get("code"), plan)
            result = TICKET_RESULTS.fullmatch(path)
            if result:
                return HTTPStatus.CREATED, receive(self.store, db, result[1], body)
        raise LookupError("No action at this address.")


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status, payload, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def send_json(self, status, data):
        self.send_body(status, json.dumps(data, allow_nan=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/workbench":
            self.send_json(HTTPStatus.OK, self.server.workbench.overview())
        elif path in STATIC:
            name, media_type = STATIC[path]
            self.send_body(HTTPStatus.OK, (ROOT / "web" / name).read_bytes(), media_type)
        else:
            try:
                result = self.server.workbench.studio.get(path)
                if result is None:
                    raise LookupError("Page not found.")
                if isinstance(result, tuple):
                    payload, content_type = result
                    self.send_body(HTTPStatus.OK, payload.encode("utf-8"), content_type)
                else:
                    self.send_json(HTTPStatus.OK, result)
            except LookupError as error:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": str(error)})
            except ValueError as error:
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})

    def do_POST(self):
        try:
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Send this action as JSON.")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536:
                raise ValueError("Expected a JSON body no larger than 64 KiB.")
            body = object_body(json.loads(self.rfile.read(size)))
            status, result = self.server.workbench.post(urlsplit(self.path).path, body)
        except Conflict as error:
            status, result = HTTPStatus.CONFLICT, {"error": str(error)}
        except LookupError as error:
            status, result = HTTPStatus.NOT_FOUND, {"error": str(error)}
        except (ValueError, UnicodeError) as error:
            status, result = HTTPStatus.BAD_REQUEST, {"error": str(error)}
        self.send_json(status, result)


def server(store, host="127.0.0.1", port=8000):
    instance = ThreadingHTTPServer((host, port), Handler)
    instance.workbench = Workbench(store)
    return instance


def main():
    parser = argparse.ArgumentParser(description="Run the Graintrace studio workbench.")
    parser.add_argument("--db", type=Path, default=Path("var/graintrace.sqlite3"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo", action="store_true", help="Load the synthetic study into an empty archive.")
    args = parser.parse_args()
    store = Store(args.db)
    if args.demo:
        store.seed(ROOT / "data" / "studio.json")
    with server(store, args.host, args.port) as instance:
        print(f"Graintrace is listening on {args.host}:{instance.server_port}", flush=True)
        try:
            instance.serve_forever()
        except KeyboardInterrupt:
            pass
