"""Month-end, year-end, outage and ordering behaviour of the collector and the preparation tools."""

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bot
from bot import GitHub, Upstream, clear_previous_output, notify_sources, prepare_statement, propose_item, record_notifications, scan
from prepare import export_statement, genesis_manifest
from schema import Invalid, load
from validate import ROOT, RATES, fingerprint, history, manifest_hash, memo, validate, validate_data

REPO = Path(__file__).resolve().parents[1]
CLAIM = '/bounty claim\n{"related_party":false,"relationship":null,"team_member":false,"advisory":null}'


class Source:
    """A public repository with merge times and an advisory-free history, as the collector reads it."""

    def __init__(self, merged_at="2026-08-02T00:00:00Z"):
        self.merged_at = merged_at

    def request(self, path, method="GET", body=None):
        if "/pulls/" in path:
            return {"merged_at": self.merged_at}
        raise AssertionError(path)


def item(number, claimed, user=123):
    """A pull request, its claim, the maintainer approval and the trusted labels."""
    url = f"https://github.com/iceroot-network/example/pull/{number}"
    issue = {"id": number, "number": number, "html_url": url, "user": {"id": user}, "state": "closed",
             "pull_request": {}, "labels": [{"name": "bounty: tier 3"}, {"name": "bounty: approved"}]}
    events = [{"id": number * 10 + i, "event": "labeled", "actor": {"id": 42}, "label": label,
               "created_at": claimed} for i, label in enumerate(issue["labels"])]
    claim = {"id": number * 100, "user": {"id": user}, "html_url": url + "#issuecomment-1", "created_at": claimed,
             "updated_at": claimed, "body": CLAIM}
    approval = {"id": number * 100 + 1, "user": {"id": 42}, "created_at": claimed, "updated_at": claimed,
                "body": f"/bounty approve {user} {claim['id']}"}
    return issue, [claim, approval], events


class Base(unittest.TestCase):
    def setUp(self):
        self.data, self.config = validate(REPO)
        self.config["maintainer_ids"] = [42]

    def propose(self, number, claimed, merged="2026-08-02T00:00:00Z", notes=None):
        issue, comments, events = item(number, claimed)
        propose_item(Source(merged), "iceroot-network/example", issue, comments, events, self.data, self.config, notes)
        return self.data["entries"][f"DEV-{len(self.data['entries']):04d}"]


class Claims(Base):
    def test_other_participants_bad_declaration_does_not_block_the_approved_claim(self):
        issue, comments, events = item(1, "2026-08-01T00:00:00Z")
        stray = {"id": 5, "user": {"id": 456}, "created_at": "2026-08-01T00:00:00Z", "updated_at": "2026-08-01T00:00:00Z",
                 "body": '/bounty claim\n{"related_party":false}'}
        broken = dict(stray, id=6, body="/bounty claim\n{not json")
        notes = []
        propose_item(Source(), "iceroot-network/example", issue, [stray, broken] + comments, events, self.data, self.config, notes)
        self.assertEqual(list(self.data["entries"]), ["DEV-0001"])
        self.assertTrue(any("comment 6" in n for n in notes), notes)
        validate_data(self.data, self.config)

    def test_invalid_declaration_of_the_approved_claim_still_stops_it(self):
        issue, comments, events = item(1, "2026-08-01T00:00:00Z")
        comments[0]["body"] = '/bounty claim\n{"related_party":false}'
        with self.assertRaisesRegex(Invalid, "unknown or missing claim fields"):
            propose_item(Source(), "iceroot-network/example", issue, comments, events, self.data, self.config)

    def test_crlf_after_the_command_is_accepted(self):
        issue, comments, events = item(1, "2026-08-01T00:00:00Z")
        comments[0]["body"] = comments[0]["body"].replace("/bounty claim\n", "/bounty claim\r\n")
        propose_item(Source(), "iceroot-network/example", issue, comments, events, self.data, self.config)
        self.assertEqual(self.data["entries"]["DEV-0001"]["status"], "proposed")

    def test_malformed_link_post_does_not_drop_the_claim(self):
        issue, comments, events = item(1, "2026-08-01T00:00:00Z")
        bad = {"id": 9, "user": {"id": 456}, "html_url": "https://example.com/x", "created_at": "2026-08-01T00:00:00Z",
               "updated_at": "2026-08-01T00:00:00Z", "body": '/bounty link\n{"testnet_address":"x"}'}
        notes = []
        bot.collect_links([bad] + comments, self.data, notes)
        self.assertEqual(self.data["bindings"], {})
        self.assertTrue(any("comment 9" in n for n in notes), notes)


class Outage(Base):
    def test_http_failures_are_split_into_missing_and_outage(self):
        api = GitHub()
        for code, expected in ((404, Invalid), (410, Invalid), (503, Upstream), (429, Upstream), (403, Upstream)):
            error = HTTPError("https://api.github.com/x", code, "x", {}, io.BytesIO())
            self.addCleanup(error.close)
            with self.subTest(code=code), patch("bot.urlopen", side_effect=error), self.assertRaises(expected):
                api.request("/repos/iceroot-network/example/pulls/1")
        self.assertTrue(issubclass(Upstream, OSError) and not issubclass(Upstream, Invalid))

    def test_partial_outage_stops_the_scan_and_writes_nothing(self):
        issue, comments, events = item(1, "2026-08-01T00:00:00Z")
        second, more, more_events = item(2, "2026-08-01T00:00:00Z")

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def urlopen(request, timeout=0):
            path = request.full_url.split("api.github.com")[1].split("?")[0]
            if path == "/orgs/iceroot-network/repos":
                body = [{"full_name": "iceroot-network/example", "private": False}]
            elif path == "/repos/iceroot-network/example/issues":
                body = [issue, second]
            elif path.endswith("/comments"):
                body = comments if "/1/" in path else more
            elif path.endswith("/events"):
                body = events if "/1/" in path else more_events
            elif path.endswith("/pulls/1"):
                body = {"merged_at": "2026-08-02T00:00:00Z"}
            else:
                raise HTTPError(request.full_url, 503, "unavailable", {}, io.BytesIO())
            return Response(json.dumps(body).encode())
        schemas = {folder: load(REPO / "schemas" / f"{kind}.schema.json")
                   for folder, kind in (("entries", "entry"), ("bounties", "bounty"), ("bindings", "binding"))}
        with patch("bot.urlopen", side_effect=urlopen), self.assertRaises(Upstream):
            scan(GitHub(), self.data, self.config, schemas)
        with tempfile.TemporaryDirectory() as folder, patch("bot.urlopen", side_effect=urlopen), \
                patch("bot.validate", return_value=(self.data, self.config)), \
                patch("sys.argv", ["bot.py", "--root", str(REPO), "--output", folder + "/out"]), \
                redirect_stderr(io.StringIO()) as error:
            self.assertEqual(bot.main(), 1)
            self.assertFalse((Path(folder) / "out").exists())
        self.assertIn("Bot stopped", error.getvalue())


class Programs(Base):
    def test_paused_or_closed_program_queues_new_rewards_without_a_cap(self):
        for status in ("paused", "closed"):
            with self.subTest(status=status):
                self.data, self.config = validate(REPO)
                self.config["maintainer_ids"] = [42]
                self.data["programs"]["DEV"]["status"] = status
                notes = []
                entry = self.propose(1, "2026-08-01T00:00:00Z", notes=notes)
                self.assertEqual((entry["status"], entry["budget_period"]), ("queued", None))
                self.assertTrue(any(status in n for n in notes), notes)
                validate_data(self.data, self.config)

    def test_reward_earned_before_closure_still_validates(self):
        entry = self.propose(1, "2026-08-01T00:00:00Z")
        self.data["programs"]["DEV"]["status"] = "closed"
        validate_data(self.data, self.config)
        self.assertEqual(entry["status"], "proposed")

    def test_rollover_keeps_older_queued_rewards_ahead_of_newer_proposals(self):
        self.config["mainnet_at"] = "2026-07-01T00:00:00Z"
        self.data["programs"]["DEV"]["yearly_cap"] = str(500 * ROOT)
        self.config["pools"][1]["bounty_yearly_cap"] = str(500 * ROOT)
        statuses = [self.propose(n, claimed, merged=claimed)["status"] for n, claimed in
                    ((1, "2026-08-01T00:00:00Z"), (2, "2026-09-01T00:00:00Z"), (3, "2027-01-01T00:00:00Z"),
                     (4, "2027-07-02T00:00:00Z"))]
        self.assertEqual(statuses, ["proposed", "proposed", "queued", "queued"])
        self.assertEqual(self.data["entries"]["DEV-0004"]["budget_period"], None)
        validate_data(self.data, self.config)

    def test_claim_before_merge_is_booked_in_the_year_of_acceptance(self):
        self.config["mainnet_at"] = "2026-07-01T00:00:00Z"
        entry = self.propose(1, "2027-06-30T23:59:50Z", merged="2027-07-01T00:00:10Z")
        self.assertEqual((entry["earned_at"], entry["budget_period"]), ("2027-07-01T00:00:10Z", "year-2"))
        validate_data(self.data, self.config)

    def test_rate_change_keeps_earlier_rewards_valid(self):
        table = {**RATES, "tier-3": 300}
        schedule = [("1970-01-01T00:00:00Z", RATES), ("2026-09-01T00:00:00Z", table)]
        old = self.propose(1, "2026-08-01T00:00:00Z")
        with patch("validate.RATE_SCHEDULE", schedule):
            new = self.propose(2, "2026-09-02T00:00:00Z", merged="2026-09-02T00:00:00Z")
            validate_data(self.data, self.config)
            self.assertEqual((old["amount"], new["amount"]), (str(250 * ROOT), str(300 * ROOT)))
            self.data["bounties"]["DEV-0002"]["amount"] = self.data["entries"]["DEV-0002"]["amount"] = str(250 * ROOT)
            with self.assertRaisesRegex(Invalid, "provisional table"):
                validate_data(self.data, self.config)


class Statements(unittest.TestCase):
    def setUp(self):
        self.data, self.config = validate(REPO, True)

    def reward(self, number, earned, approved, status="approved", period="year-1"):
        entry = copy.deepcopy(self.data["entries"]["DEV-0001"])
        bounty = copy.deepcopy(self.data["bounties"]["DEV-0001"])
        key = f"DEV-{number:04d}"
        entry.update(id=key, earned_at=earned, status=status, budget_period=period, evidence=[f"https://example.com/c/{number}"],
                     approval={"pull_request": "https://example.com/approval", "at": approved})
        entry["fingerprint"] = fingerprint(entry)
        entry["memo"] = memo(entry)
        bounty.update(id=key, entry=key, source=f"https://example.com/c/{number}", recorded_at=earned)
        self.data["entries"][key], self.data["bounties"][key] = entry, bounty
        return entry

    def statement(self, month, prepared):
        prepare_statement(self.data, self.config, month, prepared)
        return self.data["statements"]["MONTH-" + month]

    def test_late_approval_is_listed_once_in_the_month_of_approval(self):
        self.reward(3, "2030-06-30T00:00:00Z", "2030-07-02T00:00:00Z", status="earned")
        june, july = self.statement("2030-06", "2030-07-01T00:00:00Z"), self.statement("2030-07", "2030-08-01T00:00:00Z")
        listed = june["earned_entries"] + july["earned_entries"]
        self.assertEqual(listed.count("DEV-0003"), 1)
        self.assertEqual(july["earned_entries"].count("DEV-0003"), 1)
        validate_data(self.data, self.config, True)

    def test_a_statement_cannot_repeat_or_misdate_an_earning(self):
        self.reward(3, "2030-06-30T00:00:00Z", "2030-06-30T12:00:00Z")
        first = self.statement("2030-06", "2030-07-01T00:00:00Z")
        self.assertIn("DEV-0003", first["earned_entries"])
        validate_data(self.data, self.config, True)
        second = self.statement("2030-07", "2030-08-01T00:00:00Z")
        second["earned_entries"].append("DEV-0003")
        with self.assertRaisesRegex(Invalid, "another statement month|more than one statement"):
            validate_data(self.data, self.config, True)

    def test_cancelled_reward_is_not_listed_as_an_earning(self):
        entry = self.reward(3, "2030-06-02T00:00:00Z", "2030-06-03T00:00:00Z")
        entry.update(status="cancelled", payment=None, fingerprint=None, memo=None, binding=None, budget_period="year-1")
        statement = self.statement("2030-06", "2030-07-01T00:00:00Z")
        self.assertNotIn("DEV-0003", statement["earned_entries"])
        self.assertEqual([t["entry"] for t in statement["transactions"] if t["entry"] == "DEV-0003"], [])

    def test_last_month_of_a_budget_year_reaches_the_payment_run(self):
        self.reward(3, "2031-02-01T00:00:00Z", "2031-02-02T00:00:00Z")
        statement = self.statement("2031-02", "2031-03-01T00:00:00Z")
        self.assertEqual([t["entry"] for t in statement["transactions"]], ["DEV-0003"])
        self.assertIn("DEV-0003", statement["earned_entries"])
        validate_data(self.data, self.config, True)
        statement.update(status="approved", approval={"pull_request": "https://example.com/approval", "at": "2031-03-01T00:00:00Z"})
        exported = export_statement(self.data, self.config, statement["id"], "2031-03-02T00:00:00Z")
        self.assertEqual([t["entry"] for t in exported["transactions"]], ["DEV-0003"])
        # Two statements later the reward would not be tracked in its year any more: review first.
        with self.assertRaisesRegex(Invalid, "budget period changed"):
            export_statement(self.data, self.config, statement["id"], "2032-03-02T00:00:00Z")

    def test_a_partly_paid_statement_exports_only_what_is_outstanding(self):
        self.reward(3, "2030-04-01T00:00:00Z", "2030-04-02T00:00:00Z")
        self.reward(4, "2030-04-03T00:00:00Z", "2030-04-04T00:00:00Z")
        statement = self.statement("2030-04", "2030-05-01T00:00:00Z")
        self.assertEqual([t["entry"] for t in statement["transactions"]], ["DEV-0003", "DEV-0004"])
        approval = {"pull_request": "https://example.com/approval", "at": "2030-05-01T00:00:00Z"}
        statement.update(status="approved", approval=approval)
        both = export_statement(self.data, self.config, statement["id"], "2030-05-02T00:00:00Z")
        self.assertEqual(len(both["transactions"]), 2)
        paid = self.data["entries"]["DEV-0003"]
        paid.update(status="paid", receipt={"transaction_id": "3" * 64, "height": 1,
                                            "confirmed_at": "2030-05-03T00:00:00Z", "memo": paid["memo"]})
        self.data["bounties"]["DEV-0003"]["status"] = "paid"
        validate_data(self.data, self.config, True)
        again = export_statement(self.data, self.config, statement["id"], "2030-05-04T00:00:00Z")
        self.assertEqual([t["entry"] for t in again["transactions"]], ["DEV-0004"])
        self.data["entries"]["DEV-0004"].update(status="paid", receipt={"transaction_id": "4" * 64, "height": 2,
                                                "confirmed_at": "2030-05-05T00:00:00Z", "memo": self.data["entries"]["DEV-0004"]["memo"]})
        with self.assertRaisesRegex(Invalid, "already settled"):
            export_statement(self.data, self.config, statement["id"], "2030-05-06T00:00:00Z")


class Genesis(unittest.TestCase):
    def setUp(self):
        self.data, self.config = validate(REPO, True)
        self.data["genesis"].clear()
        self.data["statements"].clear()

    def test_later_approval_is_deferred_not_fatal(self):
        entry = copy.deepcopy(self.data["entries"]["DEV-0002"])
        bounty = copy.deepcopy(self.data["bounties"]["DEV-0002"])
        entry.update(id="DEV-0004", approval={"pull_request": "https://example.com/approval", "at": "2030-02-21T00:00:00Z"},
                     earned_at="2030-02-10T00:00:00Z", evidence=["https://example.com/c/4"])
        entry["fingerprint"], entry["memo"] = fingerprint(entry), memo(entry)
        bounty.update(id="DEV-0004", entry="DEV-0004", source="https://example.com/c/4", recorded_at="2030-02-10T00:00:00Z")
        self.data["entries"]["DEV-0004"], self.data["bounties"]["DEV-0004"] = entry, bounty
        deferred = []
        manifest = genesis_manifest(self.data, self.config, "GENESIS-MAINNET", "2030-02-20T00:00:00Z", deferred, True)
        self.assertEqual(([c["entry"] for c in manifest["credits"]], deferred), (["DEV-0002"], ["DEV-0004"]))

    def test_empty_manifest_cannot_be_frozen_before_dates_are_published(self):
        data, config = validate(REPO)
        manifest = {"schema_version": 1, "example": False, "id": "GENESIS-MAINNET", "status": "frozen",
                    "cutoff": "2030-02-20T00:00:00Z", "credits": [], "sha256": ""}
        manifest["sha256"] = manifest_hash(manifest)
        data["genesis"]["GENESIS-MAINNET"] = manifest
        with self.assertRaisesRegex(Invalid, "dates must be published"):
            validate_data(data, config)
        # A mistaken empty freeze can be corrected later: it settles nothing.
        old = dict(manifest)
        manifest["status"] = "draft"
        manifest["sha256"] = manifest_hash(manifest)
        with patch("validate.subprocess.check_output", side_effect=["genesis/GENESIS-MAINNET.json\n", json.dumps(old)]):
            history(REPO, "a" * 40, data)


class Display(unittest.TestCase):
    def test_settlement_retires_the_awaiting_binding_label(self):
        data, _ = validate(REPO, True)
        data["entries"]["DEV-0001"]["status"] = "paid"
        data["bounties"]["DEV-0001"]["status"] = "paid"
        paid = [n for n in record_notifications(data) if n["marker"] == "DEV-0001-paid"][0]
        self.assertEqual((paid["label"], paid["retire_label"]), ("bounty: paid", "bounty: awaiting binding"))

        class API:
            writable = True

            def __init__(self):
                self.comments, self.writes = [], []
                self.labels = [{"name": "bounty: awaiting binding"}, {"name": "enhancement"}]

            def pages(self, path):
                return self.comments

            def request(self, path, method="GET", body=None):
                if method == "POST" and path.endswith("/comments"):
                    self.comments.append(body)
                elif method == "POST":
                    self.labels += [{"name": x} for x in body["labels"]]
                elif method == "DELETE":
                    self.labels = [x for x in self.labels if x["name"] != path.rsplit("/", 1)[1].replace("%3A", ":").replace("%20", " ")]
                if method != "GET":
                    self.writes.append((method, path))
                return {"private": False, "labels": self.labels}
        api = API()
        paid["source"] = "https://github.com/iceroot-network/example/pull/1"
        self.assertEqual(notify_sources(api, [paid]), 1)
        self.assertEqual(sorted(x["name"] for x in api.labels), ["bounty: paid", "enhancement"])
        writes = len(api.writes)
        self.assertEqual(notify_sources(api, [paid]), 0)
        self.assertEqual(len(api.writes), writes)


class Output(unittest.TestCase):
    def test_old_proposals_do_not_survive_a_new_run(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            for name in ("statements/MONTH-2029-01.json", "statements/MONTH-2029-02.json", "entries/DEV-0009.json"):
                (out / name).parent.mkdir(exist_ok=True)
                (out / name).write_text("{}")
            (out / "notes.txt").write_text("keep")
            (out / "other").mkdir()
            (out / "other/a.json").write_text("{}")
            removed = clear_previous_output(out, {"statements/MONTH-2029-02.json": "{}"})
            self.assertEqual(removed, ["entries/DEV-0009.json", "statements/MONTH-2029-01.json"])
            self.assertTrue((out / "statements/MONTH-2029-02.json").exists())
            self.assertTrue((out / "notes.txt").exists() and (out / "other/a.json").exists())

    def test_a_clean_rerun_reports_and_removes_the_stale_files(self):
        with tempfile.TemporaryDirectory() as folder:
            stale = Path(folder) / "statements/MONTH-2029-01.json"
            stale.parent.mkdir()
            stale.write_text("{}")
            with patch("sys.argv", ["bot.py", "--root", str(REPO), "--offline", "--output", folder]), redirect_stdout(io.StringIO()):
                self.assertEqual(bot.main(), 0)
            self.assertFalse(stale.exists())
            review = json.loads((Path(folder) / "review.json").read_text())
            self.assertEqual((review["updates"], review["removed_previous_run_files"]), ([], ["statements/MONTH-2029-01.json"]))


if __name__ == "__main__":
    unittest.main()
