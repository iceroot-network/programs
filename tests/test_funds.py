"""Offline tests for the records of the Development Fund and the Ecosystem Fund."""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from funds import KINDS, following, quarter, totals, validate, validate_data
from schema import Invalid, check, load
from test_payment_export import BOB, BOB2, SENDERS
from validate import ROOT

REPO = Path(__file__).resolve().parents[1]
SCHEMA = load(REPO / "schemas/fund-record.schema.json")

DAVE = "ice163t03tlrwjtlyfg9xf5z7w3pgjvpdkwl325l74zzh8zk8w6lvvpspmqxjc"


class Funds(unittest.TestCase):
    def setUp(self):
        self.data, self.funds, self.config = validate(REPO, True)
        self.records, self.summaries = self.data.values()
        self.deposit, self.conversion, self.hosting = (self.records[key] for key in ("DF-0001", "DF-0002", "DF-0003"))
        self.grant, self.payment = self.records["EF-0001"], self.records["EF-0002"]
        self.summary = self.summaries["DF-2030-Q1"]

    def valid(self):
        validate_data(self.funds, self.config, self.data, True)

    def refused(self, pattern, change):
        """Load the examples again, apply one change and expect a refusal."""
        with self.subTest(pattern):
            self.setUp()
            change()
            with self.assertRaisesRegex(Invalid, pattern):
                self.valid()

    def file(self, item, key, **changes):
        """File a changed copy of a record or summary under another id."""
        folder = self.summaries if "Q" in key else self.records
        folder[key] = copy.deepcopy(item) | {"id": key} | changes

    def test_live_and_example_sets(self):
        for folder, items in validate(REPO)[0].items():
            self.assertTrue(all(not item["example"] for item in items.values()), folder)
            self.assertTrue(self.data[folder] and all(item["example"] for item in self.data[folder].values()), folder)

    def test_two_separate_funds(self):
        live = load(REPO / "funds/funds.json")["funds"]
        self.assertEqual({fund["id"]: fund["share_basis_points"] for fund in live}, {"development": 500, "ecosystem": 500})
        for fund, example in zip(live, self.funds["funds"], strict=True):
            self.assertEqual(fund | {"address": None}, example | {"address": None})
        self.refused("pool and fund accounts must be distinct",
                     lambda: self.funds["funds"][1].update(address="example-development-fund"))
        self.refused("pool and fund accounts must be distinct",
                     lambda: self.funds["funds"][1].update(address="example-reserve-pool"))
        self.refused("the two funds are development and ecosystem", lambda: self.funds["funds"][1].update(id="development"))

    def test_readme_explains_every_choice(self):
        text = (REPO / "funds/README.md").read_text(encoding="utf-8")
        for fund in self.funds["funds"]:
            self.assertIn(f"| **{fund['label']}** | 5% | {fund['purpose'].removesuffix('.')} |", text)
            for category in fund["categories"]:
                self.assertIn(f"| `{category['id']}` | {category['label']} |", text)
        for choice in SCHEMA["properties"]["relationship"]["enum"][1:] + SCHEMA["$defs"]["group"]["enum"]:
            self.assertIn(f"`{choice}`", text)

    def test_records_start_after_mainnet_genesis(self):
        missing = "records need the published mainnet time and fund address"
        self.refused(missing, lambda: self.config.update(mainnet_at=None))
        self.refused(missing, lambda: self.funds["funds"][0].update(address=None))
        self.refused("DF-0001: record predates mainnet", lambda: self.config.update(mainnet_at="2030-03-12T00:00:01Z"))
        self.setUp()
        self.config["mainnet_at"] = self.deposit["at"]
        self.valid()
        self.config["mainnet_at"] = None
        for fund in self.funds["funds"]:
            fund["address"] = None
        self.records.clear()
        self.summaries.clear()
        self.valid()

    def test_wrong_sums_are_refused(self):
        self.refused("DF-0001: recipient total mismatch", lambda: self.deposit.update(amount=str(1000 * ROOT + 1)))
        self.refused("DF-0001: repeated recipient", lambda: self.deposit["transfer"].update(recipients=[
            {"address": "example-exchange-account", "amount": str(part * ROOT)} for part in (400, 600)]))
        self.refused("DF-0002: source total mismatch", lambda: self.conversion.update(amount=str(600 * ROOT - 1)))
        self.refused("DF-0003: source total mismatch", lambda: self.hosting.update(sources=[]))
        for field, value in (("records", ["DF-0001"]), ("transferred", "1"), ("fees", "0"), ("converted", "0"), ("spent", []),
                             ("related_party", {"transferred": "0", "converted": "0", "spent": "0"})):
            self.refused(f"DF-2030-Q1: {field} must be", lambda: self.summary.update({field: value}))
        balance = int(self.summary["closing_balance"])
        self.refused(f"closing balance must be {balance}", lambda: self.summary.update(closing_balance=str(balance + 1)))
        self.refused("opening balance must be 0", lambda: self.summary.update(opening_balance="1"))

    def test_exchange_deposit_is_not_a_conversion(self):
        del self.records["DF-0002"], self.records["DF-0003"]
        self.summary.update(totals({"DF-0001": self.deposit}))
        self.assertEqual((self.summary["transferred"], self.summary["converted"]), (str(1000 * ROOT), "0"))
        self.valid()
        self.summary["converted"] = self.deposit["amount"]
        with self.assertRaisesRegex(Invalid, 'converted must be "0"'):
            self.valid()
        self.refused("DF-0003: expenditure cannot draw on transfer to exchange",
                     lambda: self.hosting["sources"][0].update(record="DF-0001"))

    def test_links_between_records(self):
        unknown = "DF-0002: source is not a record of this fund"
        self.refused(unknown, lambda: self.conversion["sources"][0].update(record="DF-0009"))
        self.refused(unknown, lambda: self.conversion["sources"][0].update(record="EF-0001"))
        self.refused("DF-0001: transfer cannot draw on conversion",
                     lambda: self.deposit.update(sources=[{"record": "DF-0002", "amount": "1"}]))
        self.refused("DF-0002: conversion cannot draw on transfer to payee",
                     lambda: self.deposit["transfer"].update(destination="payee"))
        self.refused("DF-0002: source is later than the record", lambda: self.conversion.update(at="2030-03-11T23:59:59Z"))
        self.refused("DF-0002: kind and details disagree", lambda: self.conversion.update(conversion=None))
        self.refused("DF-0003: kind and details disagree", lambda: self.hosting.update(transfer=self.deposit["transfer"]))
        self.refused("DF-0001: id and fund disagree", lambda: self.deposit.update(fund="ecosystem"))
        self.refused("EF-0001: transaction recorded twice", lambda: self.grant["transfer"].update(transaction_id="1" * 64))
        self.refused("EF-0001: the fund's own account is not a recipient",
                     lambda: self.grant["transfer"]["recipients"][0].update(address="example-ecosystem-fund"))
        self.refused("EF-0002: the transfer did not pay this address",
                     lambda: self.payment["expenditure"]["recipient"].update(value="example-other-account"))
        for field in ("purpose", "note"):
            with self.assertRaisesRegex(Invalid, "invalid format"):
                check(self.hosting | {field: " "}, SCHEMA)
        for account in ("example-development-fund", "example-reserve-pool"):
            self.refused("EF-0001: a transfer to a pool or fund account needs relationship mono-labs",
                         lambda: self.grant["transfer"]["recipients"][0].update(address=account))
        more = str(1000 * ROOT + 1)
        self.refused("DF-0001: later records use more ROOT than it holds",
                     lambda: self.conversion.update(amount=more, sources=[{"record": "DF-0001", "amount": more}]))

    def test_related_party_is_required(self):
        for record in self.records.values():
            for field in ("related_party", "relationship"):
                with self.subTest(record["id"], field=field), self.assertRaisesRegex(Invalid, "missing required fields"):
                    check({key: value for key, value in record.items() if key != field}, SCHEMA)
        with self.assertRaisesRegex(Invalid, "relationship: invalid choice"):
            check(self.hosting | {"relationship": "friend"}, SCHEMA)
        disagree = "DF-0003: related-party mark and relationship disagree"
        self.refused(disagree, lambda: self.hosting.update(related_party=False))
        self.refused(disagree, lambda: self.hosting.update(relationship=None))
        self.refused("DF-0001: a transfer to Mono Labs is a related-party transfer",
                     lambda: self.deposit["transfer"].update(destination="mono-labs"))
        self.refused("EF-0002: relationship differs from the transfer",
                     lambda: self.grant.update(related_party=True, relationship="founder"))
        for kind, value in (("group", "founders"), ("organization", "Mono Labs R&D LLC")):
            self.refused("EF-0002: recipient and relationship disagree",
                         lambda: self.payment["expenditure"].update(recipient={"type": kind, "value": value}))

    def test_pool_and_fund_transfer_needs_mono_labs(self):
        for account in ("example-reserve-pool", "example-development-fund"):
            with self.subTest(account=account):
                self.setUp()
                self.grant["transfer"]["recipients"][0]["address"] = account
                self.payment["expenditure"]["recipient"] = {"type": "address", "value": account}
                for record in (self.grant, self.payment):
                    record.update(related_party=True, relationship="founder")
                with self.assertRaisesRegex(Invalid, "EF-0001: a transfer to a pool or fund account needs relationship mono-labs"):
                    self.valid()
                for record in (self.grant, self.payment):
                    record.update(related_party=True, relationship="mono-labs")
                self.valid()

        with self.subTest("non-address expenditure from payee transfer"):
            self.setUp()
            self.grant["transfer"]["recipients"][0]["address"] = "example-reserve-pool"
            self.payment["expenditure"]["recipient"] = {"type": "organization", "value": "Long-term reserve pool"}
            for record in (self.grant, self.payment):
                record.update(related_party=True, relationship="founder")
            with self.assertRaisesRegex(Invalid, "EF-0001: a transfer to a pool or fund account needs relationship mono-labs"):
                self.valid()
            self.grant.update(related_party=True, relationship="mono-labs")
            with self.assertRaisesRegex(Invalid, "EF-0002: relationship differs from the transfer"):
                self.valid()
            self.payment.update(related_party=True, relationship="mono-labs")
            self.valid()

        with self.subTest("mixed published and other recipients"):
            self.setUp()
            self.grant["transfer"]["recipients"] = [
                {"address": "example-reserve-pool", "amount": str(100 * ROOT)},
                {"address": "example-library-account", "amount": str(150 * ROOT)},
            ]
            self.payment.update(amount=str(100 * ROOT), sources=[{"record": "EF-0001", "amount": str(100 * ROOT)}])
            self.payment["expenditure"]["recipient"] = {"type": "address", "value": "example-reserve-pool"}
            self.file(self.payment, "EF-0003", amount=str(150 * ROOT),
                      sources=[{"record": "EF-0001", "amount": str(150 * ROOT)}],
                      expenditure={"category": "independent-developers",
                                   "recipient": {"type": "address", "value": "example-library-account"}})
            records = (self.grant, self.payment, self.records["EF-0003"])
            for record in records:
                record.update(related_party=True, relationship="founder")
            with self.assertRaisesRegex(Invalid, "EF-0001: a transfer to a pool or fund account needs relationship mono-labs"):
                self.valid()
            for record in records:
                record.update(related_party=True, relationship="mono-labs")
            self.valid()
            for related, relationship in ((False, None), (True, "founder")):
                self.records["EF-0003"].update(related_party=related, relationship=relationship)
                with self.assertRaisesRegex(Invalid, "EF-0003: relationship differs from the transfer"):
                    self.valid()

    def test_expenditure_to_published_address_needs_mono_labs(self):
        def sync_summary():
            self.summary.update(totals({key: item for key, item in self.records.items() if key.startswith("DF-")}))

        for account in ("example-reserve-pool", "example-ecosystem-fund"):
            with self.subTest(source="conversion", account=account):
                self.setUp()
                self.hosting["expenditure"]["recipient"] = {"type": "address", "value": account}
                for related, relationship in ((False, None), (True, "founder")):
                    self.hosting.update(related_party=related, relationship=relationship)
                    sync_summary()
                    with self.assertRaisesRegex(Invalid, "DF-0003: an expenditure to a pool or fund account needs relationship mono-labs"):
                        self.valid()
                self.hosting.update(related_party=True, relationship="mono-labs")
                sync_summary()
                self.valid()

        with self.subTest(source="transfer to mono-labs"):
            self.setUp()
            self.deposit["transfer"]["destination"] = "mono-labs"
            self.deposit.update(related_party=True, relationship="mono-labs")
            self.file(self.hosting, "DF-0004", amount=str(100 * ROOT),
                      sources=[{"record": "DF-0001", "amount": str(100 * ROOT)}],
                      expenditure={"category": "other",
                                   "recipient": {"type": "address", "value": "example-reserve-pool"}})
            for related, relationship in ((False, None), (True, "founder")):
                self.records["DF-0004"].update(related_party=related, relationship=relationship)
                sync_summary()
                with self.assertRaisesRegex(Invalid, "DF-0004: an expenditure to a pool or fund account needs relationship mono-labs"):
                    self.valid()
            self.records["DF-0004"].update(related_party=True, relationship="mono-labs")
            sync_summary()
            self.valid()

    def test_recipient_is_no_private_person(self):
        paid = self.hosting["expenditure"]
        for changes in ({"purpose": "Hosting, contact name@example.com"}, {"note": "@name"},
                        {"evidence": ["https://example.com/@name"]},
                        {"expenditure": paid | {"recipient": {"type": "organization", "value": "@name"}}},
                        {"expenditure": paid | {"recipient": {"type": "group", "value": "Full Name"}}},
                        {"expenditure": paid | {"recipient": {"type": "person", "value": "Full Name"}}}):
            with self.subTest(changes), self.assertRaisesRegex(Invalid, "invalid format|invalid choice|no schema choice"):
                check(self.hosting | changes, SCHEMA)

    def test_category_belongs_to_the_fund(self):
        self.refused("EF-0002: not a category of the Ecosystem Fund",
                     lambda: self.payment["expenditure"].update(category="compensation"))
        self.refused("DF-0003: not a category of the Development Fund",
                     lambda: self.hosting["expenditure"].update(category="public-goods"))

    def test_summaries_follow_each_other(self):
        self.assertEqual([quarter("2030-03-31T23:59:59Z"), quarter("2030-04-01T00:00:00Z")], ["2030-Q1", "2030-Q2"])
        self.assertEqual([following("2030-Q3"), following("2030-Q4")], ["2030-Q4", "2031-Q1"])
        height, balance = self.summary["last_height"], self.summary["closing_balance"]

        def second(key="DF-2030-Q2", **changes):
            empty = totals({}) | {"prepared_at": "2030-07-01T00:00:00Z", "last_height": height + 1,
                                  "opening_balance": balance, "block_rewards": "0"}
            self.file(self.summary, key, **empty | changes)

        def deposit(height):
            transfer = self.deposit["transfer"] | {"transaction_id": "3" * 64, "height": height}
            self.file(self.deposit, "DF-0004", at="2030-04-01T00:00:00Z", transfer=transfer)
            sums = totals({"DF-0004": self.records["DF-0004"]})
            second(**sums, closing_balance=str(int(balance) - int(sums["transferred"]) - int(sums["fees"])))

        second()
        self.valid()
        deposit(height + 1)
        self.valid()
        self.refused("DF-0004: height lies outside DF-2030-Q2", lambda: deposit(height))
        self.refused("DF-2030-Q3: the next summary covers 2030-Q2", lambda: second("DF-2030-Q3"))
        self.refused(f"DF-2030-Q2: opening balance must be {balance}", lambda: second(opening_balance="0"))
        self.refused("DF-2030-Q2: the quarter has not ended", lambda: second(prepared_at="2030-06-30T23:59:59Z"))
        self.refused("DF-2030-Q2: last_height must grow", lambda: second(last_height=height))
        self.refused("DF-2030-Q2: other_received and other_fees need a note",
                     lambda: second(other_received="1", closing_balance=str(int(balance) + 1)))
        self.refused("DF-0001: height lies outside DF-2030-Q1", lambda: self.summary.update(last_height=118799))
        self.setUp()
        self.summary["last_height"] = self.deposit["transfer"]["height"]
        self.valid()

    def test_direct_payment_needs_its_expenditure(self):
        sums = totals({"EF-0001": self.grant, "EF-0002": self.payment})
        closing = int(self.summary["block_rewards"]) - int(sums["transferred"]) - int(sums["fees"])
        self.file(self.summary, "EF-2030-Q1", fund="ecosystem", **sums, closing_balance=str(closing))
        self.valid()
        del self.records["EF-0002"]
        self.summaries["EF-2030-Q1"].update(totals({"EF-0001": self.grant}))
        with self.assertRaisesRegex(Invalid, "EF-0001: a payment needs expenditure records for its full amount"):
            self.valid()

    def test_payment_through_mono_labs(self):
        self.deposit["transfer"]["destination"] = "mono-labs"
        self.deposit.update(related_party=True, relationship="mono-labs")
        pay = {"category": "compensation", "recipient": {"type": "group", "value": "team-members"}}
        self.file(self.hosting, "DF-0004", amount=str(ROOT), sources=[{"record": "DF-0001", "amount": str(ROOT)}],
                  related_party=True, relationship="team-member", expenditure=pay)
        self.summary.update(totals({key: item for key, item in self.records.items() if key.startswith("DF-")}))
        self.valid()
        self.refused("DF-0003: recipient and relationship disagree", lambda: self.hosting.update(expenditure=pay))

    def test_other_movements_count_in_the_balance(self):
        closing, note = int(self.summary["closing_balance"]), "A returned deposit and a key change"
        self.summary.update(other_received="5", other_fees="2", note=note, closing_balance=str(closing + 3))
        self.valid()
        self.refused("closing balance must be", lambda: self.summary.update(other_fees="2", note=note))

    def test_correction_is_a_new_revision(self):
        part = str(300 * ROOT)
        fixed = {"amount": part, "sources": [{"record": "DF-0002", "amount": part}], "note": "Corrected amount"}
        self.refused("DF-2030-Q1: spent must be", lambda: self.file(self.hosting, "DF-0003-2", **fixed))
        counted = {"DF-0001": self.deposit, "DF-0002": self.conversion, "DF-0003": self.records["DF-0003-2"]}
        self.file(self.summary, "DF-2030-Q1-2", **totals(counted), note="Counts DF-0003-2")
        self.valid()
        self.refused("DF-0003: a correction needs a note",
                     lambda: self.file(self.hosting, "DF-0003-2", **fixed | {"note": None}))
        self.refused("DF-0003: a correction keeps the kind",
                     lambda: self.file(self.deposit, "DF-0003-2", note="Recorded as the wrong kind"))
        self.refused("DF-0003: a revision is missing", lambda: self.file(self.hosting, "DF-0003-3", **fixed))
        self.refused("DF-0003: only a correction can cancel a record", lambda: self.hosting.update(cancelled=True))
        self.refused('DF-2030-Q1: records must be \\["DF-0001", "DF-0002"\\]',
                     lambda: self.file(self.hosting, "DF-0003-2", cancelled=True, note="Recorded by mistake"))
        self.refused("DF-0002: source is not a record of this fund",
                     lambda: self.file(self.deposit, "DF-0001-2", cancelled=True, note="Recorded by mistake"))


class Script(unittest.TestCase):
    """Run the script on a small repository in which the worked examples stand in for merged live records."""

    # Git variables of a surrounding hook must never reach these commands.
    ENVIRONMENT = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    LIVE = {'"example": true': '"example": false', "example-exchange-account": BOB, "example-library-account": BOB2,
            "example-development-fund": SENDERS["campaigns"], "example-ecosystem-fund": SENDERS["community"]}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        files = {"tests/example-config.json": "config.json", "tests/example-funds.json": "funds/funds.json"}
        files |= {f"schemas/{path.name}": f"schemas/{path.name}" for path in (REPO / "schemas").glob("*.json")}
        for data in KINDS:
            files |= {f"{data}/examples/{path.name}": f"{data}/{path.name}" for path in (REPO / data).glob("examples/*.json")}
        for source, target in files.items():
            text = (REPO / source).read_text(encoding="utf-8")
            for old, new in self.LIVE.items():
                text = text.replace(old, new)
            (self.root / target).parent.mkdir(parents=True, exist_ok=True)
            (self.root / target).write_text(text, encoding="utf-8")
        shutil.copytree(REPO / "funds/records/examples", self.root / "funds/records/examples")
        shutil.copy(REPO / "funds/README.md", self.root / "funds")
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.base = self.git("write-tree")

    def git(self, *arguments):
        return subprocess.check_output(["git", *arguments], cwd=self.root, env=self.ENVIRONMENT, text=True).strip()

    @contextmanager
    def changed(self, name, change):
        """Change one JSON file for the time of a check."""
        path = self.root / "funds" / f"{name}.json"
        before = path.read_text(encoding="utf-8")
        value = json.loads(before)
        change(value)
        path.write_text(json.dumps(value), encoding="utf-8")
        try:
            yield path.stem
        finally:
            path.write_text(before, encoding="utf-8")

    def script(self, *arguments):
        done = subprocess.run([sys.executable, REPO / "scripts/funds.py", "--root", self.root, *arguments],
                              env=self.ENVIRONMENT, capture_output=True, text=True)
        return done.returncode, (done.stdout + done.stderr).strip()

    def test_new_record_passes(self):
        self.assertEqual(self.script("--base", self.base), (0, "Validated 2 funds and 6 live records."))
        record = load(self.root / "funds/records/EF-0001.json") | {"id": "EF-0003", "at": "2030-04-02T00:00:00Z"}
        record["transfer"]["transaction_id"] = "3" * 64
        (self.root / "funds/records/EF-0003.json").write_text(json.dumps(record), encoding="utf-8")
        passed = (0, "Validated 2 funds and 7 live records.")
        self.assertEqual(self.script("--base", self.base), passed)
        self.git("rm", "-rq", "--cached", "funds")
        self.assertEqual(self.script("--base", self.git("write-tree")), passed, "a base without the folder has no history")
        self.assertEqual(self.script("--base", "HEAD"), (1, "Validation failed: base must be a full commit hash"))

    def test_changed_or_removed_record_is_refused(self):
        for name in ("records/DF-0002", "records/EF-0002", "summaries/DF-2030-Q1"):
            with self.subTest(name), self.changed(name, lambda value: value.update(note="Changed later")) as key:
                self.assertEqual(self.script()[0], 0)
                self.assertEqual(self.script("--base", self.base),
                                 (1, f"Validation failed: {key}: a merged record cannot change or disappear"))
        (self.root / "funds/records/EF-0002.json").unlink()
        self.assertEqual(self.script()[0], 0)
        self.assertEqual(self.script("--base", self.base),
                         (1, "Validation failed: EF-0002: a merged record cannot change or disappear"))

    def test_published_address_cannot_change(self):
        with self.changed("funds", lambda value: value["funds"][1].update(address=DAVE)):
            self.assertEqual(self.script()[0], 0)
            self.assertEqual(self.script("--base", self.base),
                             (1, "Validation failed: Ecosystem Fund: published address changed"))

    def test_first_address_can_be_published(self):
        with self.changed("funds", lambda value: value["funds"][1].update(address=None)):
            self.git("add", "funds")
            base = self.git("write-tree")
        self.assertEqual(self.script("--base", base), (0, "Validated 2 funds and 6 live records."))

    def test_invalid_files_are_refused(self):
        wrong, checksum = BOB2[:-1] + "q", "invalid Bech32m checksum"
        for name, change, message in (
                ("records/DF-0001", lambda value: value.update(amount="1"), "DF-0001: recipient total mismatch"),
                ("records/DF-0003", lambda value: value.pop("related_party"), "DF-0003.json: missing required fields"),
                ("records/EF-0001", lambda value: value["transfer"]["recipients"][0].update(address=wrong), checksum),
                ("records/EF-0002", lambda value: value["expenditure"]["recipient"].update(value=wrong), checksum),
                ("funds", lambda value: value["funds"][0].update(address=wrong), checksum),
                ("funds", lambda value: value["funds"][0].update(share_basis_points=501), "wrong constant"),
                ("../config", lambda value: value.update(team=1), "unknown fields {'team'}")):
            with self.subTest(name, message=message), self.changed(name, change):
                code, output = self.script()
                self.assertEqual(code, 1)
                self.assertTrue(output.startswith("Validation failed: ") and output.endswith(message), output)


if __name__ == "__main__":
    unittest.main()
