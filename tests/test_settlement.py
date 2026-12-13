"""Offline monthly closes with synthetic approvals and receipts."""

import copy
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from bot import prepare_statement
from prepare import export_statement
from schema import Invalid, check, instant, load
from validate import budget_period, fingerprint, history, memo, month_end, validate, validate_data

REPO = Path(__file__).resolve().parents[1]


def utc(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def approve(statement):
    statement.update(status="approved", approval={"pull_request": "https://example.com/approval",
                                                  "at": statement["prepared_at"]})


def settle(data, key, at):
    entry = data["entries"][key]
    entry.update(status="paid", receipt={"transaction_id": f"{int(key.split('-')[1]):064x}",
                                         "height": 1, "confirmed_at": at, "memo": entry["memo"]})
    data["bounties"][key]["status"] = "paid"


class Settlement(unittest.TestCase):
    def setUp(self):
        self.reset_records()

    def reset_records(self):
        self.data, self.config = validate(REPO, True)
        self.data["statements"].clear()
        self.data["genesis"].clear()
        for folder in ("bounties", "entries"):
            del self.data[folder]["DEV-0002"]
        self.entry = self.data["entries"]["DEV-0001"]
        self.schema = load(REPO / "schemas/statement.schema.json")

    def close(self, month, at=None):
        at = at or utc(month_end(month) + timedelta(minutes=37, seconds=1))
        prepare_statement(self.data, self.config, month, at)
        statement = self.data["statements"]["MONTH-" + month]
        check(statement, self.schema)
        validate_data(self.data, self.config, True)
        return statement

    def anniversary(self, launch, anniversary):
        self.config["mainnet_at"] = utc(launch)
        earned = anniversary - timedelta(hours=1)
        self.entry["earned_at"] = self.data["bounties"]["DEV-0001"]["recorded_at"] = utc(earned)
        self.entry["approval"]["at"] = utc(earned + timedelta(minutes=10))
        self.assertEqual(budget_period(self.config, earned), "year-1")
        self.assertEqual(budget_period(self.config, anniversary), "year-2")
        month = utc(earned)[:7]
        exports = []
        for _ in range(3):
            statement = self.close(month)
            approve(statement)
            at = statement["prepared_at"]
            validate_data(self.data, self.config, True)
            if statement["transactions"]:
                rows = export_statement(self.data, self.config, statement["id"], at)["transactions"]
                exports.extend(row["entry"] for row in rows)
                settle(self.data, "DEV-0001", at)
                validate_data(self.data, self.config, True)
                with self.assertRaisesRegex(Invalid, "already settled"):
                    export_statement(self.data, self.config, statement["id"], at)
            before = copy.deepcopy(statement)
            self.assertEqual(self.close(month), before)
            month = at[:7]
        self.assertEqual(exports, ["DEV-0001"])
        self.assertEqual([e for s in self.data["statements"].values() for e in s["earned_entries"]], exports)
        self.assertEqual(self.entry["budget_period"], "year-1")

    def test_72_anniversary_schedules(self):
        for month in range(1, 13):
            for day, hour in ((1, 0), (1, 18), (2, 0), (5, 18), (15, 0), (28, 0)):
                launch = datetime(2030, month, day, hour, tzinfo=timezone.utc)
                with self.subTest(launch=launch):
                    self.reset_records()
                    self.anniversary(launch, launch.replace(year=2031))

    def test_leap_day_launch_and_leap_year_close(self):
        for launch, anniversary in (("2032-02-29T12:00:00Z", "2033-02-28T12:00:00Z"),
                                    ("2031-03-01T00:00:00Z", "2032-03-01T00:00:00Z")):
            with self.subTest(launch=launch):
                self.reset_records()
                self.anniversary(instant(launch), instant(anniversary))

    def test_late_approval_keeps_the_original_reservation(self):
        self.entry["approval"]["at"] = "2031-06-02T00:00:00Z"
        statement = self.close("2031-06")
        approve(statement)
        rows = export_statement(self.data, self.config, statement["id"], statement["prepared_at"])["transactions"]
        self.assertEqual([row["entry"] for row in rows], ["DEV-0001"])
        old = json.dumps(self.entry)
        self.entry["budget_period"] = "year-2"
        with patch("validate.subprocess.check_output", side_effect=["entries/DEV-0001.json\n", old]):
            with self.assertRaisesRegex(Invalid, "reservation"):
                history(REPO, "a" * 40, self.data)

    def test_receipt_can_follow_the_anniversary_but_no_backdated_reservation(self):
        statement = self.close("2031-01")
        approve(statement)
        export_statement(self.data, self.config, statement["id"], "2031-02-28T23:59:59Z")
        settle(self.data, "DEV-0001", "2031-03-01T00:00:01Z")
        validate_data(self.data, self.config, True)
        self.entry["budget_period"] = "pre-mainnet"
        with self.assertRaisesRegex(Invalid, "wrong yearly budget period"):
            validate_data(self.data, self.config, True)

    def second_payee(self):
        first = self.data["bindings"][self.entry["binding"]]
        other = copy.deepcopy(first)
        other.update(id="LINK-9999999997-0001", github_user_id=9999999997, post_author_id=9999999997,
                     post_url="https://example.com/other", message=first["message"].replace("9999999999", "9999999997"))
        other["mainnet"].update(address="example-other", memo="iceroot:bind:v1 example-other")
        self.data["bindings"][other["id"]] = other
        entry = copy.deepcopy(self.entry)
        entry.update(id="DEV-0002", github_user_id=other["github_user_id"], binding=other["id"])
        entry["payment"]["recipients"][0]["address"] = other["mainnet"]["address"]
        entry.update(fingerprint=fingerprint(entry), memo=memo(entry))
        self.data["entries"][entry["id"]] = entry
        self.data["bounties"][entry["id"]] = dict(self.data["bounties"]["DEV-0001"], id=entry["id"],
            entry=entry["id"], github_user_id=entry["github_user_id"], source="https://example.com/other")
        return entry

    def test_pending_change_isolated_until_reviewed_replacement(self):
        self.config["binding_deadline"] = None
        self.second_payee()
        march = self.close("2030-03")
        approve(march)
        self.assertEqual(len(march["transactions"]), 2)
        first = self.data["bindings"][self.entry["binding"]]
        change = dict(first, id="LINK-9999999999-0002", previous=first["id"], status="pending",
                      post_url="https://example.com/change", posted_at="2030-04-02T00:00:00Z",
                      effective_at="2030-04-09T00:00:00Z", verification=None, mainnet=None)
        self.data["bindings"][change["id"]] = change
        validate_data(self.data, self.config, True)
        held = []
        now = "2030-04-03T00:00:00Z"
        ready = export_statement(self.data, self.config, march["id"], now, held)
        self.assertEqual([row["entry"] for row in ready["transactions"]], ["DEV-0002"])
        self.assertEqual([row["entry"] for row in held], ["DEV-0001"])
        self.assertIn("newer account link", held[0]["reason"])
        self.assertNotIn("held", ready)
        settle(self.data, "DEV-0002", now)
        with self.assertRaisesRegex(Invalid, "held.*DEV-0001.*newer account link"):
            export_statement(self.data, self.config, march["id"], now)
        for month in ("2030-03", "2030-04", "2030-04"):
            notes = []
            prepare_statement(self.data, self.config, month, "2030-05-01T00:37:00Z", notes)
            self.assertTrue(any("DEV-0001 reserved in MONTH-2030-03, held" in n for n in notes))
            self.assertFalse(any("DEV-0002" in n for n in notes))
        self.assertEqual(self.data["statements"]["MONTH-2030-04"]["transactions"], [])
        validate_data(self.data, self.config, True)

        # After review, release just the unpaid row. Keep the independent receipt and both earnings.
        march["transactions"] = [row for row in march["transactions"] if row["entry"] == "DEV-0002"]
        march["status"] = "paid"
        change.update(status="verified", verification=dict(first["verification"], at="2030-05-02T00:00:00Z"),
                      mainnet=dict(first["mainnet"], at="2030-05-03T00:00:00Z", address="example-replacement",
                                   memo="iceroot:bind:v1 example-replacement"))
        self.entry["binding"] = change["id"]
        self.entry["payment"]["recipients"][0]["address"] = "example-replacement"
        self.entry.update(fingerprint=fingerprint(self.entry), memo=memo(self.entry))
        may = self.close("2030-05")
        approve(may)
        ready = export_statement(self.data, self.config, may["id"], may["prepared_at"])
        self.assertEqual([row["entry"] for row in ready["transactions"]], ["DEV-0001"])
        self.assertEqual(ready["transactions"][0]["payment"]["recipients"][0]["address"], "example-replacement")
        settle(self.data, "DEV-0001", may["prepared_at"])
        self.assertEqual(self.close("2030-06")["transactions"], [])
        self.assertEqual(march["earned_entries"], ["DEV-0001", "DEV-0002"])
