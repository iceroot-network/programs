import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from bot import collect_links, prepare_statement
from schema import Invalid, check, instant, load
from validate import (ROOT, address, binding_at, budget_period, fingerprint, history,
                      manifest_hash, memo, validate, validate_data)
from prepare import export_statement, genesis_manifest
from support import blank_live
from test_settlement import approve, settle

REPO = Path(__file__).resolve().parents[1]
CONFIGS = ("config.json", "tests/example-config.json")


class Records(unittest.TestCase):
    def setUp(self):
        self.data, self.config = validate(REPO, True)
        self.entry = self.data["entries"]["DEV-0001"]
        self.binding = self.data["bindings"]["LINK-9999999999-0001"]

    def invalid(self, pattern):
        with self.assertRaisesRegex(Invalid, pattern):
            validate_data(self.data, self.config, True)

    def test_live_and_example_datasets(self):
        data, config = validate(REPO)
        self.assertLessEqual({"SEC", "BUG", "DEV"}, {k for k, p in data["programs"].items() if p["bounty"]})
        for pool in config["pools"]:
            if pool["address"] is not None:
                address(pool["address"], "ice")
        for folder, records in data.items():
            self.assertTrue(all(not r["example"] for r in records.values()), folder)
            self.assertTrue(all(r["example"] for r in self.data[folder].values()), folder)

        payable = {}
        for key, bounty in data["bounties"].items():
            credit_only = bounty["status"] == "accepted" and bounty["amount"] == "0"
            if bounty["status"] in {"duplicate", "rejected"} or credit_only:
                self.assertIsNone(bounty["entry"], key)
            else:
                self.assertIn(bounty["status"], {"accepted", "paid", "credited"}, key)
                self.assertGreater(int(bounty["amount"]), 0, key)
                self.assertEqual(bounty["entry"], key)
                payable[key] = bounty["amount"]
        self.assertEqual({key: entry["amount"] for key, entry in data["entries"].items()}, payable)

    def test_fixed_fingerprint_vector(self):
        preimage = b"iceroot-entry:v1|DEV-0001|example-developer-pool|example-mainnet-account=250000000000000000000|1"
        self.assertEqual(fingerprint(self.entry), hashlib.sha256(preimage).hexdigest())
        old = self.entry["fingerprint"]
        self.entry["title"] = "Corrected public title"
        self.assertEqual(fingerprint(self.entry), old)

    def test_noninteger_amounts(self):
        schema = load(REPO / "schemas/entry.schema.json")
        for value in [1, 1.0, True, "-1", "1.1", "1e18", "01", "+1", "0", "1\n"]:
            with self.subTest(value=value), self.assertRaises(Invalid):
                entry = copy.deepcopy(self.entry)
                entry["amount"] = value
                check(entry, schema)

    def test_real_sdk_key_and_signature_fit_the_binding_schema(self):
        # Made once with the Go SDK on the official testnet identity (see bindings/README.md).
        real = self.data["bindings"]["LINK-9999999998-0001"]
        self.assertEqual((len(real["public_key"]), len(real["signature"])), (3904, 6618))
        self.assertTrue(real["testnet_address"].startswith("tice1") and len(real["testnet_address"]) == 63)
        schema = load(REPO / "schemas/binding.schema.json")
        check(real, schema)
        base64_key, base64_signature = "A" * 2604, "A" * 4412
        for key, signature in ((base64_key, base64_signature), ("a" * 8192, "a" * 16384)):
            other = copy.deepcopy(real)
            other["public_key"], other["signature"] = key, signature
            check(other, schema)
        for field, size in (("public_key", 8193), ("signature", 16385)):
            other = copy.deepcopy(real)
            other[field] = "a" * size
            with self.assertRaisesRegex(Invalid, "too long"):
                check(other, schema)

    def test_unknown_fields(self):
        self.entry["extra"] = 1
        with self.assertRaisesRegex(Invalid, "unknown fields"):
            check(self.entry, load(REPO / "schemas/entry.schema.json"))

    def test_schema_fails_closed(self):
        with self.assertRaisesRegex(Invalid, "unsupported schema keywords"):
            check("anything", {"unknownKeyword": True})

    def test_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.json"
            path.write_text('{"id":1,"id":2}')
            with self.assertRaisesRegex(Invalid, "duplicate JSON key"):
                load(path)

    def test_program_budget(self):
        self.data["programs"]["DEV"]["budget"] = str(499 * ROOT)
        self.invalid("program budget exceeded")

    def test_program_yearly_cap(self):
        self.data["programs"]["DEV"]["yearly_cap"] = str(249 * ROOT)
        self.invalid("yearly cap exceeded")

    def test_pool_total(self):
        self.config["pools"][1]["allocation"] = str(499 * ROOT)
        self.invalid("pool allocation exceeded")

    def test_pool_allocations_add_up_to_the_genesis_supply(self):
        millions = {"security": 30, "developer": 20, "participation": 20,
                    "campaigns": 10, "reserve": 10, "community": 10}
        for name in CONFIGS:
            with self.subTest(config=name):
                allocations = {p["id"]: int(p["allocation"]) for p in load(REPO / name)["pools"]}
                self.assertEqual(allocations, {key: n * 10**6 * ROOT for key, n in millions.items()})
                self.assertEqual(sum(allocations.values()), 10**26)

    def test_readme_states_every_allocation(self):
        text = (REPO / "README.md").read_text(encoding="utf-8")
        for pool in load(REPO / "config.json")["pools"]:
            self.assertIn(f"| **{pool['label']}** | `{int(pool['allocation']) // ROOT:,}` |", text)

    def test_no_pool_for_founders_or_a_team(self):
        for name in CONFIGS:
            for pool in load(REPO / name)["pools"]:
                self.assertNotRegex(f"{pool['id']} {pool['label']}".lower(), "founder|shareholder|team")
        team = dict(self.config["pools"][-1], id="team", label="Team pool", address="example-team-pool")
        seventh = dict(self.config, pools=self.config["pools"] + [team])
        with self.assertRaisesRegex(Invalid, "too many items"):
            check(seventh, load(REPO / "schemas/config.schema.json"))
        self.config["pools"][-1] = team
        self.invalid("only the six program pools belong in the list")

    def test_program_can_draw_on_the_participation_pool(self):
        for folder in ("statements", "genesis"):
            self.data[folder].clear()
        self.data["programs"]["DEV"]["pool"] = "participation"
        for entry in self.data["entries"].values():
            entry["payment"]["pool_address"] = "example-participation-pool"
            entry["fingerprint"] = fingerprint(entry)
            entry["memo"] = memo(entry)
        validate_data(self.data, self.config, True)
        self.config["pools"][2]["allocation"] = str(499 * ROOT)
        self.invalid("participation: pool allocation exceeded")

    def test_shared_pool_cap_cannot_be_split_between_programs(self):
        data, config = blank_live(REPO)
        config["pools"][0]["bounty_yearly_cap"] = str(600 * ROOT)
        for code in ("SEC", "BUG"):
            data["programs"][code]["bounty"] = True
            rating, amount = ("low", 500) if code == "SEC" else ("bug", 250)
            key = code + "-0001"
            entry = copy.deepcopy(self.entry)
            entry.update(id=key, program=code, amount=str(amount * ROOT), status="proposed", payment=None,
                         fingerprint=None, memo=None, binding=None, approval=None, budget_period="pre-mainnet")
            data["entries"][key] = entry
            bounty = copy.deepcopy(self.data["bounties"]["DEV-0001"])
            bounty.update(id=key, entry=key, source=f"https://example.com/{code}", rating=rating,
                          amount=entry["amount"], kind="security" if code == "SEC" else "bug")
            data["bounties"][key] = bounty
        with self.assertRaisesRegex(Invalid, "shared yearly bounty cap exceeded"):
            validate_data(data, config)

    def test_related_party_disclosure(self):
        self.entry["relationship"] = None
        self.invalid("related-party mark")

    def test_memo_fingerprint_mismatch(self):
        self.entry["fingerprint"] = "0" * 64
        self.invalid("fingerprint mismatch")

    def test_memo_exact_spaces(self):
        self.entry["memo"] += " "
        self.invalid("memo mismatch")

    def test_recipient_total(self):
        self.entry["payment"]["recipients"][0]["amount"] = "1"
        self.invalid("recipient total mismatch")

    def test_wrong_pool(self):
        self.entry["payment"]["pool_address"] = "example-security-pool"
        self.invalid("wrong pool account")

    def test_early_effective_time(self):
        self.binding["effective_at"] = "2030-01-07T23:59:59Z"
        self.invalid("exactly seven days")

    def test_early_binding_transaction(self):
        self.binding["mainnet"]["at"] = "2030-01-07T23:59:59Z"
        self.invalid("transaction precedes seven-day wait")

    def test_binding_boundary(self):
        binding_at(self.binding, 9999999999, "2030-01-08T00:00:00Z", self.data["bindings"], self.config)
        with self.assertRaisesRegex(Invalid, "seven-day wait ended"):
            binding_at(self.binding, 9999999999, "2030-01-07T23:59:59Z", self.data["bindings"], self.config)

    def collect_change(self, posted):
        payload = {k: self.binding[k] for k in ("testnet_address", "signed_at", "message", "public_key", "signature")}
        payload["message"] = payload["message"].replace(payload["signed_at"], posted)
        payload["signed_at"] = posted
        comment = {"id": 27, "html_url": "https://example.com/change", "user": {"id": self.binding["github_user_id"]},
                   "created_at": posted, "updated_at": posted, "body": "/bounty link\n" + json.dumps(payload)}
        notes = []
        with patch("bot.validate_data", side_effect=lambda data, config: validate_data(data, config, True)):
            collect_links([comment], self.data, notes, config=self.config)
        self.assertEqual(notes, [])
        self.assertEqual(self.data["bindings"]["LINK-9999999999-0002"]["previous"], self.binding["id"])

    def test_changed_link_requires_full_wait(self):
        self.collect_change("2030-03-31T00:00:00Z")
        statement = self.data["statements"]["MONTH-2030-03"]
        approve(statement)
        validate_data(self.data, self.config, True)
        now = "2030-04-02T00:00:00Z"
        with self.assertRaisesRegex(Invalid, "held.*DEV-0001.*newer account link"):
            export_statement(self.data, self.config, statement["id"], now)
        self.data["statements"].clear()
        notes = []
        prepare_statement(self.data, self.config, statement["month"], now, notes)
        self.assertEqual(self.data["statements"][statement["id"]]["transactions"], [])
        self.assertIn("DEV-0001 held: a newer account link", notes[0])

    def test_receipt_survives_a_change_in_either_recording_order(self):
        original = self.data
        for first in ("link", "receipt"):
            with self.subTest(first=first):
                self.data = copy.deepcopy(original)
                statement = self.data["statements"]["MONTH-2030-03"]
                approve(statement)
                export_statement(self.data, self.config, statement["id"], statement["prepared_at"])
                posted = "2030-04-01T00:30:00Z"
                if first == "link":
                    self.collect_change(posted)
                settle(self.data, "DEV-0001", "2030-04-01T01:00:00Z")
                validate_data(self.data, self.config, True)
                if first == "receipt":
                    statement["status"] = "paid"
                    self.collect_change(posted)
                else:
                    with self.assertRaisesRegex(Invalid, "already settled"):
                        export_statement(self.data, self.config, statement["id"], "2030-04-02T00:00:00Z")

    def test_receipt_uses_the_link_at_preparation(self):
        statement = self.data["statements"]["MONTH-2030-03"]
        approve(statement)
        export_statement(self.data, self.config, statement["id"], statement["prepared_at"])
        self.binding.update(status="revoked", revoked_at="2030-04-01T00:30:00Z")
        settle(self.data, "DEV-0001", "2030-04-01T01:00:00Z")
        validate_data(self.data, self.config, True)
        self.binding["revoked_at"] = statement["prepared_at"]
        self.invalid("not verified at payment time")

    def test_wrong_post_author(self):
        self.binding["post_author_id"] = 1234568
        self.invalid("different author")

    def test_backdated_signed_time_cannot_reduce_wait(self):
        self.binding["signed_at"] = "2029-12-01T00:00:00Z"
        self.binding["message"] = self.binding["message"].replace("2030-01-01", "2029-12-01")
        validate_data(self.data, self.config, True)
        self.binding["effective_at"] = "2029-12-08T00:00:00Z"
        self.invalid("exactly seven days")

    def test_wrong_binding_memo(self):
        self.binding["mainnet"]["memo"] = "iceroot:bind:v1 example-another-account"
        self.invalid("wrong binding memo")

    def test_unverified_binding_cannot_pay(self):
        self.binding["status"] = "pending"
        self.invalid("binding unverified")

    def test_statement_cannot_repeat_payout(self):
        second = copy.deepcopy(self.data["statements"]["MONTH-2030-03"])
        second.update(id="MONTH-2030-04", month="2030-04", prepared_at="2030-05-01T00:00:00Z")
        self.data["statements"][second["id"]] = second
        self.invalid("repeated across payment statements")

    def test_prelaunch_no_transfer(self):
        self.config["mainnet_at"] = None
        self.invalid("cannot prepare transfers before mainnet")

    def test_statement_wrong_payment(self):
        self.data["statements"]["MONTH-2030-03"]["transactions"][0]["amount"] = "1"
        self.invalid("statement payment mismatch")

    def test_wrong_year_cannot_bypass_cap(self):
        self.entry["budget_period"] = "year-2"
        self.invalid("wrong yearly budget period")

    def test_payment_cannot_predate_statement_approval(self):
        statement = self.data["statements"]["MONTH-2030-03"]
        statement.update(status="approved", approval={"pull_request": "https://example.com/approval", "at": "2030-04-02T00:00:00Z"})
        self.entry.update(status="paid", receipt={"transaction_id": "2" * 64, "height": 1,
                          "confirmed_at": "2030-04-01T00:00:00Z", "memo": self.entry["memo"]})
        self.data["bounties"]["DEV-0001"]["status"] = "paid"
        self.invalid("receipt predates statement approval")

    def test_credited_reward_needs_frozen_manifest(self):
        self.data["entries"]["DEV-0002"]["status"] = "credited"
        self.data["bounties"]["DEV-0002"]["status"] = "credited"
        self.invalid("missing from frozen genesis manifest")

    def test_revocation_preserves_history_but_stops_new_payment(self):
        self.binding.update(status="revoked", revoked_at="2030-04-03T00:00:00Z")
        validate_data(self.data, self.config, True)
        with self.assertRaisesRegex(Invalid, "not verified at payment time"):
            binding_at(self.binding, 9999999999, "2030-04-03T00:00:00Z", self.data["bindings"], self.config)

    def test_genesis_hash(self):
        self.data["genesis"]["GENESIS-EXAMPLE"]["sha256"] = "0" * 64
        self.invalid("manifest hash mismatch")

    def test_genesis_binding_revocation(self):
        self.data["statements"].clear()
        manifest = self.data["genesis"]["GENESIS-EXAMPLE"]
        self.binding.update(status="revoked", revoked_at="2030-02-25T00:00:00Z")
        validate_data(self.data, self.config, True)
        manifest["status"] = "frozen"
        manifest["sha256"] = manifest_hash(manifest)
        for at, moment in ((manifest["cutoff"], "cutoff"), (self.binding["revoked_at"], "mainnet_at"),
                           (self.config["mainnet_at"], "mainnet_at")):
            with self.subTest(at=at):
                self.binding["revoked_at"] = at
                self.invalid(f"DEV-0002.*{moment}.*not verified")
        self.binding["revoked_at"] = "2030-03-01T00:00:01Z"
        validate_data(self.data, self.config, True)

    def test_frozen_genesis_rechecks_pending_links(self):
        self.data["statements"].clear()
        original = self.data
        for posted, moment in (("2030-02-19T00:00:00Z", "cutoff"), ("2030-02-25T00:00:00Z", "mainnet_at"),
                               (self.config["mainnet_at"], "mainnet_at")):
            with self.subTest(posted=posted):
                self.data = copy.deepcopy(original)
                self.collect_change(posted)
                manifest = self.data["genesis"]["GENESIS-EXAMPLE"]
                draft = json.dumps(manifest)
                manifest["status"] = "frozen"
                manifest["sha256"] = manifest_hash(manifest)
                validate_data(self.data, self.config, True)
                path = "genesis/GENESIS-EXAMPLE.json"
                for base in ([""], [path, draft]):
                    with patch("validate.subprocess.check_output", side_effect=base):
                        with self.assertRaisesRegex(Invalid, f"DEV-0002.*{moment}.*newer account link"):
                            history(REPO, "a" * 40, self.data, self.config)

    def test_link_read_after_freeze_only_holds_later_rewards(self):
        self.data["statements"].clear()
        manifest = self.data["genesis"]["GENESIS-EXAMPLE"]
        manifest["status"] = "frozen"
        manifest["sha256"] = manifest_hash(manifest)
        frozen = json.dumps(manifest)
        self.collect_change("2030-02-25T00:00:00Z")
        with patch("validate.subprocess.check_output", side_effect=["genesis/GENESIS-EXAMPLE.json", frozen]):
            history(REPO, "a" * 40, self.data, self.config)
        self.assertEqual(manifest, json.loads(frozen))
        notes = []
        prepare_statement(self.data, self.config, "2030-03", "2030-04-01T00:00:00Z", notes)
        self.assertEqual(self.data["statements"]["MONTH-2030-03"]["transactions"], [])
        self.assertIn("DEV-0001 held: a newer account link", notes[0])

    def test_genesis_and_monthly_no_double_payment(self):
        manifest = self.data["genesis"]["GENESIS-EXAMPLE"]
        manifest["credits"][0]["entry"] = "DEV-0001"
        manifest["sha256"] = manifest_hash(manifest)
        self.invalid("duplicate genesis or monthly allocation")

    def test_team_excluded(self):
        self.config["team_ids"] = [9999999999]
        self.entry.update(status="proposed", approval=None)
        self.invalid("team members cannot earn")

    def test_joining_the_team_keeps_earlier_approved_reward_valid(self):
        self.config["team_ids"] = [9999999999]
        validate_data(self.data, self.config, True)

    def test_bounty_rates_enforced(self):
        self.data["bounties"]["DEV-0001"]["rating"] = "tier-2"
        self.invalid("amount differs from provisional table")

    def test_proposed_statement_cannot_export(self):
        with self.assertRaisesRegex(Invalid, "must be approved"):
            export_statement(self.data, self.config, "MONTH-2030-03", "2030-04-02T00:00:00Z")

    def test_approved_export_is_unsigned(self):
        statement = self.data["statements"]["MONTH-2030-03"]
        statement.update(status="approved", approval={"pull_request": "https://example.com/approval", "at": "2030-04-01T00:00:00Z"})
        exported = export_statement(self.data, self.config, statement["id"], "2030-04-02T00:00:00Z")
        self.assertEqual(exported["transactions"][0]["memo"], memo(self.entry))
        self.assertNotIn("signature", json.dumps(exported))

    def test_export_stops_at_year_boundary(self):
        statement = self.data["statements"]["MONTH-2030-03"]
        statement.update(status="approved", approval={"pull_request": "https://example.com/approval", "at": "2030-04-01T00:00:00Z"})
        with self.assertRaisesRegex(Invalid, "budget period changed"):
            export_statement(self.data, self.config, statement["id"], "2031-03-01T00:00:00Z")

    def test_period_anniversaries(self):
        self.assertEqual(budget_period(self.config, instant("2030-02-28T23:59:59Z")), "pre-mainnet")
        self.assertEqual(budget_period(self.config, instant("2030-03-01T00:00:00Z")), "year-1")
        self.assertEqual(budget_period(self.config, instant("2031-03-01T00:00:00Z")), "year-2")

    def test_fake_address_rejected_live(self):
        with self.assertRaises(Invalid):
            address("example-mainnet-account", "ice")

    def test_history_retains_ids(self):
        old = self.entry
        with patch("validate.subprocess.check_output", side_effect=["entries/DEV-0001.json\n", json.dumps(old)]):
            del self.data["entries"]["DEV-0001"]
            with self.assertRaisesRegex(Invalid, "historical id removed"):
                history(REPO, "a" * 40, self.data)

    def test_history_settled_records_immutable(self):
        old = copy.deepcopy(self.entry)
        old["status"] = "paid"
        with patch("validate.subprocess.check_output", side_effect=["entries/DEV-0001.json\n", json.dumps(old)]):
            with self.assertRaisesRegex(Invalid, "settled record changed"):
                history(REPO, "a" * 40, self.data)

    def approved_reward(self, change, *, approval=True):
        """An accepted bounty and its entry on the base, then `change(bounty, entry)`, then the history check."""
        bounty, entry = self.data["bounties"]["DEV-0001"], self.entry
        entry["approval"] = {"pull_request": "https://example.com/approval", "at": "2026-09-01T00:00:00Z"} if approval else None
        base = {f"bounties/{bounty['id']}.json": json.dumps(bounty), f"entries/{entry['id']}.json": json.dumps(entry)}
        change(bounty, entry)
        with patch("validate.subprocess.check_output", side_effect=["\n".join(base) + "\n", *base.values()]):
            history(REPO, "a" * 40, self.data)

    def test_history_keeps_the_terms_of_an_approved_reward(self):
        def price(bounty, entry):
            bounty.update(rating="tier-1", amount=str(5000 * ROOT))
            entry["amount"] = bounty["amount"]

        def price_and_withdraw(bounty, entry):
            price(bounty, entry)
            entry["approval"] = None

        def drop_the_bounty(bounty, entry):
            bounty.update(status="rejected", entry=None)

        original = copy.deepcopy(self.data)
        for change in (price, price_and_withdraw, drop_the_bounty,
                       lambda bounty, entry: bounty.update(rating="posted"),
                       lambda bounty, entry: bounty.update(kind="bug", rating="bug"),
                       lambda bounty, entry: bounty.update(claim_url="https://example.com/another-claim"),
                       lambda bounty, entry: entry.update(amount=str(1 * ROOT))):
            with self.subTest(change=change):
                self.data.clear()
                self.data.update(copy.deepcopy(original))
                self.entry = self.data["entries"]["DEV-0001"]
                with self.assertRaisesRegex(Invalid, "approved reward changed"):
                    self.approved_reward(change)

    def test_history_lets_an_approved_reward_move_on(self):
        def cancel(bounty, entry):
            bounty.update(status="rejected", entry=None)
            entry.update(status="cancelled")

        original = copy.deepcopy(self.data)
        for name, change, approval in (
                ("unchanged", lambda bounty, entry: None, True),
                ("approval withdrawn", lambda bounty, entry: entry.update(approval=None, status="proposed"), True),
                ("cancelled", cancel, True),
                ("rated again before its approval", lambda bounty, entry: (
                    bounty.update(rating="tier-1", amount=str(5000 * ROOT)), entry.update(amount=str(5000 * ROOT))), False)):
            with self.subTest(name):
                self.data.clear()
                self.data.update(copy.deepcopy(original))
                self.entry = self.data["entries"]["DEV-0001"]
                self.approved_reward(change, approval=approval)

    def test_one_claim_comment_backs_one_bounty(self):
        first = self.data["bounties"]["DEV-0001"]
        first["claim_url"] = "https://github.com/iceroot-network/programs/issues/1#issuecomment-100"
        second = copy.deepcopy(first)
        second.update(id="DEV-0999", source="https://github.com/iceroot-network/programs/issues/2", status="rejected",
                      rating="none", amount="0", entry=None)
        self.data["bounties"]["DEV-0999"] = second
        for link in (first["claim_url"], "https://github.com/IceRoot-Network/Programs/issues/1#issuecomment-100",
                     "https://github.com/iceroot-network/renamed/issues/1#issuecomment-100"):
            with self.subTest(link):
                second["claim_url"] = link
                with self.assertRaisesRegex(Invalid, "claim comment has more than one bounty record"):
                    validate_data(self.data, self.config, True)
        for link in ("https://github.com/iceroot-network/programs/issues/2#issuecomment-101", None):
            with self.subTest(link):
                second["claim_url"] = link
                validate_data(self.data, self.config, True)

    def test_history_link_change_needs_new_revision(self):
        old = copy.deepcopy(self.binding)
        self.binding["testnet_address"] = "example-changed-account"
        with patch("validate.subprocess.check_output", side_effect=[f"bindings/{old['id']}.json\n", json.dumps(old)]):
            with self.assertRaisesRegex(Invalid, "new record and seven-day wait"):
                history(REPO, "a" * 40, self.data)


if __name__ == "__main__":
    unittest.main()
