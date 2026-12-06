import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from graintrace.archive import Store
from graintrace.http import server
from graintrace.inference.paired import evaluate_pair
from graintrace.rounds.paired_rounds import paired_preview

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "studio.json"

# Two close targets with distinct tolerances.
WARM = {"target": [64, 12, 8], "tolerance": 2.0, "name": "Linen warm"}
BRIGHT = {"target": [65, 12, 8], "tolerance": 1.5, "name": "Linen bright"}
QUERY = {"targets": [WARM, BRIGHT], "layer": "veil>field", "zone": ""}


class PairedEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        store = Store(Path(self.temp.name) / "study.sqlite3")
        store.seed(FIXTURE)
        with store.transaction() as db:
            self.history = store.history(db)

    def test_same_corrected_reading_must_pass_both_tolerances_to_be_shared(self):
        data = evaluate_pair(self.history, QUERY)
        rows = {tile["id"]: tile for tile in data["comparisons"]}
        # linen-01:A2 passes target 1 (1.414 <= 2) but not target 2 (2.236 > 1.5).
        self.assertEqual(rows["linen-01:A2"]["membership"], "first")
        self.assertTrue(rows["linen-01:A2"]["passes_first"])
        self.assertFalse(rows["linen-01:A2"]["passes_second"])
        # linen-02:B2 passes only target 2.
        self.assertEqual(rows["linen-02:B2"]["membership"], "second")
        # A zero-distance tile to target 1 is 1.0 to target 2 and passes both.
        self.assertEqual(rows["linen-01:A3"]["membership"], "shared")
        self.assertEqual(data["counts"]["shared"], 8)

    def test_missing_reference_never_qualifies_for_either_target(self):
        data = evaluate_pair(self.history, QUERY)
        row = next(tile for tile in data["comparisons"] if tile["id"] == "linen-02:C2")
        self.assertIsNone(row["distance_first"])
        self.assertIsNone(row["distance_second"])
        self.assertEqual(row["membership"], "outside")
        self.assertEqual(data["counts"]["missing_reference"], 1)

    def test_intervals_are_built_per_membership_class(self):
        data = evaluate_pair(self.history, QUERY)
        self.assertEqual([c["key"] for c in data["shared_candidates"]],
                         ["shared-b2-3-5", "shared-b3-4-5", "shared-b2-7-8"])
        # Exclusive candidates only contain the single-target readings.
        self.assertEqual([c["key"] for c in data["first_exclusive_candidates"]],
                         ["first-only-b2-3-3"])
        self.assertEqual([c["key"] for c in data["second_exclusive_candidates"]],
                         ["second-only-b2-6-6"])
        # The per-target views still include the shared evidence.
        self.assertTrue(any(c["key"] == "first-b2-3-5" for c in data["first_candidates"]))

    def test_query_validation_requires_two_targets_and_positive_tolerances(self):
        with self.assertRaises(ValueError):
            evaluate_pair(self.history, {**QUERY, "targets": [WARM]})
        broken = {"targets": [{**WARM, "tolerance": 0}, BRIGHT], "layer": "veil>field", "zone": ""}
        with self.assertRaises(ValueError):
            evaluate_pair(self.history, broken)
        identical = {"targets": [dict(WARM), dict(WARM)], "layer": "veil>field", "zone": ""}
        with self.assertRaises(ValueError):
            evaluate_pair(self.history, identical)


class PairedAllocationTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        store = Store(Path(self.temp.name) / "study.sqlite3")
        store.seed(FIXTURE)
        with store.transaction() as db:
            self.evaluation = evaluate_pair(store.history(db), QUERY)

    def preview(self, budget):
        return paired_preview(self.evaluation, {
            "candidate": "shared-b2-3-5",
            "exclusive": {"first": "first-only-b2-3-3", "second": "second-only-b2-6-6"},
            "budget": budget,
        })

    def test_shared_tile_carries_both_targets_in_one_slot(self):
        plan = self.preview(6)
        tiles = [entry for entry in plan["entries"] if entry["kind"] == "tile"]
        self.assertEqual(len(tiles), 3)
        self.assertTrue(all(entry["membership"] == "shared" for entry in tiles))
        self.assertTrue(all(entry["targets"] == [0, 1] for entry in tiles))
        self.assertEqual([entry["step"] for entry in tiles], [3, 4, 5])

    def test_remaining_room_adds_one_exclusive_tile_per_target(self):
        plan = self.preview(9)
        exclusive = [entry for entry in plan["entries"]
                     if entry["kind"] == "tile" and entry["membership"] != "shared"]
        first = [entry for entry in exclusive if entry["membership"] == "first"]
        second = [entry for entry in exclusive if entry["membership"] == "second"]
        self.assertTrue(first and second)
        self.assertTrue(all(entry["targets"] == [0] for entry in first))
        self.assertTrue(all(entry["targets"] == [1] for entry in second))
        # Tight trays hold only the shared run plus references.
        tight = self.preview(6)
        self.assertFalse(any(e["kind"] == "tile" and e["membership"] != "shared"
                             for e in tight["entries"]))

    def test_unknown_candidate_is_rejected(self):
        with self.assertRaises(LookupError):
            paired_preview(self.evaluation, {"candidate": "shared-b9-9-9", "budget": 6})

    def test_zone_filter_places_references_in_the_preferred_zone_first(self):
        store = Store(Path(self.temp.name) / "study.sqlite3")
        with store.transaction() as db:
            zoned = evaluate_pair(store.history(db), {**QUERY, "zone": "B"})
        key = zoned["shared_candidates"][0]["key"]
        plan = paired_preview(zoned, {"candidate": key, "budget": 4})
        controls = [entry["slot"] for entry in plan["entries"] if entry["kind"] == "control"]
        self.assertEqual(controls[0], "B1")



class PairedTicketHttpTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        store = Store(Path(temp.name) / "study.sqlite3")
        store.seed(FIXTURE)
        self.http = server(store, port=0)
        self.addCleanup(self.http.server_close)
        thread = Thread(target=self.http.serve_forever)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.http.shutdown)

    def request(self, path, body=None, expected=200):
        address = f"http://127.0.0.1:{self.http.server_port}{path}"
        data = json.dumps(body).encode() if body is not None else None
        request = Request(address, data, {"Content-Type": "application/json"} if data else {})
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            self.assertEqual(response.code, expected)
            if response.headers.get_content_type() == "application/json":
                return json.load(response)
            return response.read().decode()

    def issue(self, code="pair-01", budget=9):
        plan = self.request("/api/paired-preview", {
            "query": QUERY, "candidate": "shared-b2-3-5",
            "exclusive": {"first": "first-only-b2-3-3", "second": "second-only-b2-6-6"},
            "budget": budget,
        })
        body = {key: plan[key] for key in
                ("query", "candidate", "exclusive", "budget", "fingerprint")}
        return self.request("/api/tickets", {**body, "mode": "paired", "code": code}, 201)

    def returned_body(self, ticket, batch="pair-return"):
        readings = {
            entry["slot"]: [60, 0, 0] if entry["kind"] == "control" else [64, 12, 8]
            for entry in ticket["entries"]
        }
        return {"batch": batch, "label": "Paired tray return", "readings": readings}

    def test_shared_ticket_round_trip_and_per_target_slot_lists(self):
        ticket = self.issue()
        brief = self.request("/api/paired-tickets/pair-01/brief")
        # Shared slots appear for both targets; exclusive slots only for theirs.
        self.assertEqual(brief["target_slots"][0], ["A2", "A3", "B2", "C2", "C3"])
        self.assertEqual(brief["target_slots"][1], ["A2", "B2", "B3", "C2"])
        index = self.request("/api/paired-ticket-index")
        self.assertEqual(index[0]["shared"], ["A2", "B2", "C2"])
        self.assertNotIn("pair-01", [row["code"] for row in self.request("/api/ticket-index")])

        self.request("/api/tickets/pair-01/results", self.returned_body(ticket), 201)
        returned = self.request("/api/paired-tickets/pair-01/brief")
        shared_slot = next(slot for slot in returned["slots"] if slot["slot"] == "A2")
        self.assertEqual(len(shared_slot["comparisons"]), 2)
        self.assertTrue(all(value["qualifies"] for value in shared_slot["comparisons"]))
        # After return, shared slots still report per target while exclusive
        # slots report only for the single target they carry.
        csvdoc = self.request("/exports/paired-tickets/pair-01.csv")
        data_rows = csvdoc.splitlines()[1:]
        self.assertEqual(len([r for r in data_rows if ",shared," in r]), 6)
        self.assertEqual(len([r for r in data_rows if ",first," in r or ",second," in r]), 3)
        exclusive = next(r for r in data_rows if r.split(",")[1] == "B3")
        self.assertIn("Linen bright", exclusive)

    def test_worksheet_names_the_slots_for_each_target(self):
        self.issue()
        html = self.request("/exports/paired-tickets/pair-01.html")
        self.assertIn("Slots that check each target", html)
        self.assertIn("Linen warm", html)
        self.assertIn("Linen bright", html)
        csvdoc = self.request("/exports/paired-tickets/pair-01.csv")
        # Every shared tile appears twice in the CSV, once per target.
        shared_rows = [line for line in csvdoc.splitlines() if ",shared," in line]
        self.assertEqual(len(shared_rows), 6)
        # Exclusive tiles appear once, only for the target they were issued to.
        exclusive_rows = [line for line in csvdoc.splitlines()
                          if ",first," in line or ",second," in line]
        self.assertEqual(len(exclusive_rows), 3)

    def test_partial_return_is_rejected_before_any_batch_is_written(self):
        ticket = self.issue(budget=6)
        body = self.returned_body(ticket)
        del body["readings"]["C2"]
        self.request("/api/tickets/pair-01/results", body, 400)
        batches = [row["code"] for row in self.request("/api/workbench")["batches"]]
        self.assertNotIn("pair-return", batches)

    def test_stale_paired_preview_cannot_be_issued(self):
        plan = self.request("/api/paired-preview", {
            "query": QUERY, "candidate": "shared-b2-3-5", "exclusive": {}, "budget": 6,
        })
        body = {key: plan[key] for key in
                ("query", "candidate", "exclusive", "budget", "fingerprint")}
        self.request("/api/tickets", {**body, "mode": "paired", "code": "pair-stale",
                                      "fingerprint": "0" * 64}, 409)
        self.assertEqual(self.request("/api/paired-ticket-index"), [])


if __name__ == "__main__":
    unittest.main()
