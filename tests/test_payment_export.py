"""Reproduce the unsigned payment example from synthetic campaign and community records."""

import json
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from bot import prepare_statement
from prepare import export_statement
from schema import check, load
from validate import KINDS, fingerprint, memo, validate_data

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests/fixtures"
SENDERS = {"campaigns": "ice1lmuvnjt6f7v7a527zyrt43nj3d4m9u248nnwcjktj0tkn3xfk47qx6wc85",
           "community": "ice15cvu80xvfzfc08066c9tr2qtgrewx25mlql2m8rcekxvazvmsgfsva434c"}
BOB = "ice1e3g0cx8hyvefjrhwfz98nxz9jjslu7ay3w37sg3p8hfg48kaak7sgt4xqf"
BOB2 = "ice1fswpcyzh0sjr6z3m029zmkegmf9ar7fvsftnqqvsy5cs9tpwds3q9mea5y"


def synthetic_export():
    data = {folder: {} for folder in KINDS}
    config = load(REPO / "tests/example-config.json")
    program = load(REPO / "programs/examples/DEV.json")
    for pool in config["pools"]:
        pool["address"] = SENDERS.get(pool["id"])
    check(config, load(REPO / "schemas/config.schema.json"))
    rows = [("ART-0001", "campaigns", [(BOB2, 20000000000000000003), (BOB, 4999999999999999997)]),
            ("COM-0001", "community", [(BOB, 7100000000000000000)]),
            ("ART-0002", "campaigns", [(BOB2, 1000000000000000001)])]
    for day, (key, pool, recipients) in enumerate(rows, start=1):
        code = key.split("-")[0]
        data["programs"][code] = dict(program, example=False, id=code, pool=pool, bounty=False,
                                       title="Example program", rules="https://example.com/rules")
        payment = {"pool_address": SENDERS[pool],
                   "recipients": [{"address": a, "amount": str(n)} for a, n in recipients]}
        entry = dict(load(REPO / "entries/examples/DEV-0001.json"), example=False, id=key, program=code,
                     github_user_id=None, binding=None, related_party=False, relationship=None, payment=payment,
                     amount=str(sum(n for _, n in recipients)), earned_at=f"2030-04-{day:02d}T00:00:00Z",
                     approval={"pull_request": "https://example.com/approval", "at": "2030-04-12T00:00:00Z"})
        entry.update(fingerprint=fingerprint(entry), memo=memo(entry))
        data["entries"][key] = entry
    prepare_statement(data, config, "2030-04", "2030-05-01T00:37:00Z")
    statement = data["statements"]["MONTH-2030-04"]
    statement.update(status="approved", approval={"pull_request": "https://example.com/statement",
                                                  "at": "2030-05-01T12:00:00Z"})
    for folder, kind in KINDS.items():
        schema = load(REPO / f"schemas/{kind}.schema.json")
        for record in data[folder].values():
            check(record, schema)
    validate_data(data, config)
    return export_statement(data, config, statement["id"], "2030-05-02T00:00:00Z")


class PaymentExport(unittest.TestCase):
    def test_unmodified_export_and_independent_expected_fields(self):
        unsigned = synthetic_export()
        encoded = (json.dumps(unsigned, indent=2) + "\n").encode()
        self.assertEqual(encoded, (FIXTURES / "payments.json").read_bytes())
        expected = load(FIXTURES / "payments-expected.json")
        self.assertEqual(unsigned["statement"], expected["statement"])
        self.assertEqual(len(unsigned["transactions"]), len(expected["transfers"]))
        debits = Counter()
        for tx, row in zip(unsigned["transactions"], expected["transfers"]):
            for field in ("entry", "pool", "amount", "memo"):
                self.assertEqual(tx[field], row[field])
            self.assertEqual(tx["payment"]["pool_address"], row["sender"])
            self.assertEqual(tx["payment"]["recipients"], row["recipients"])
            debits[tx["pool"]] += sum(int(r["amount"]) for r in tx["payment"]["recipients"])
        self.assertEqual({k: str(n) for k, n in debits.items()}, expected["pool_debits"])
