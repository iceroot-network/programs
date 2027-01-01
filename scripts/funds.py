#!/usr/bin/env python3
"""Validate the records and summaries of the Development Fund and the Ecosystem Fund offline."""

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from schema import Invalid, check, instant, load, require
from validate import address, read_records

KINDS = {"funds/records": "fund-record", "funds/summaries": "fund-summary"}
PREFIXES = {"development": "DF", "ecosystem": "EF"}
# What each kind of record can draw its ROOT from. A transfer draws on the fund account itself.
SOURCES = {"transfer": (), "conversion": ("transfer to exchange", "transfer to mono-labs"),
           "expenditure": ("transfer to payee", "transfer to mono-labs", "conversion")}
GROUPS = {"founders": "founder", "team-members": "team-member", "Mono Labs R&D LLC": "mono-labs"}


def newest(items):
    """The newest revision of each id. DF-0001-2 corrects DF-0001, which stays on file and counts nowhere."""
    found = defaultdict(dict)
    for key, item in items.items():
        name, revision = re.fullmatch(r"([A-Z]+-\d+(?:-Q\d)?)(?:-(\d+))?", key).groups()
        found[name][int(revision or 1)] = item
    for name, revisions in found.items():
        require(set(revisions) == set(range(1, len(revisions) + 1)), f"{name}: a revision is missing")
        require(all(item["note"] for number, item in revisions.items() if number > 1),
                f"{name}: a correction needs a note")
        require(len({item.get("kind") for item in revisions.values()}) == 1, f"{name}: a correction keeps the kind")
        require(not revisions[1].get("cancelled"), f"{name}: only a correction can cancel a record")
    return {name: revisions[len(revisions)] for name, revisions in found.items()}


def quarter(at):
    """The UTC calendar quarter of a time, for example 2030-Q1."""
    moment = instant(at)
    return f"{moment.year}-Q{(moment.month + 2) // 3}"


def following(period):
    year, number = int(period[:4]), int(period[-1])
    return f"{year + number // 4}-Q{number % 4 + 1}"


def totals(records):
    """The sums a summary must repeat. Only conversion records count as converted, never a transfer."""
    amounts, related, spent, fees = defaultdict(int), defaultdict(int), defaultdict(int), 0
    for record in records.values():
        kind, amount = record["kind"], int(record["amount"])
        amounts[kind] += amount
        if record["related_party"]:
            related[kind] += amount
        if kind == "transfer":
            fees += int(record["transfer"]["fee"])
        if kind == "expenditure":
            spent[record["expenditure"]["category"]] += amount
    return {"records": sorted(records), "transferred": str(amounts["transfer"]), "fees": str(fees),
            "converted": str(amounts["conversion"]),
            "spent": [{"category": key, "amount": str(spent[key])} for key in sorted(spent)],
            "related_party": {"transferred": str(related["transfer"]), "converted": str(related["conversion"]),
                              "spent": str(related["expenditure"])}}


def check_records(accounts, records, mainnet_at, published, examples=False):
    """Check each record and the links between them. Returns the ROOT that later records use, by source."""
    used, transactions = defaultdict(int), set()
    named = defaultdict(int)
    for key, record in records.items():
        require([name for name in SOURCES if record[name]] == [record["kind"]], f"{key}: kind and details disagree")
    for key, record in records.items():
        kind, amount = record["kind"], int(record["amount"])
        require(record["related_party"] == (record["relationship"] is not None),
                f"{key}: related-party mark and relationship disagree")
        require(instant(record["at"]) >= instant(mainnet_at), f"{key}: record predates mainnet")
        if kind == "transfer":
            transfer = record["transfer"]
            recipients = transfer["recipients"]
            for recipient in recipients:
                address(recipient["address"], "ice", examples)
            require(len({r["address"] for r in recipients}) == len(recipients), f"{key}: repeated recipient")
            require(accounts[record["fund"]]["address"] not in {r["address"] for r in recipients},
                    f"{key}: the fund's own account is not a recipient")
            require(record["related_party"] or published.isdisjoint(r["address"] for r in recipients),
                    f"{key}: a transfer to a pool or fund account needs the related-party mark")
            require(sum(int(r["amount"]) for r in recipients) == amount, f"{key}: recipient total mismatch")
            require(transfer["transaction_id"] not in transactions, f"{key}: transaction recorded twice")
            transactions.add(transfer["transaction_id"])
            require(transfer["destination"] != "mono-labs" or record["relationship"] == "mono-labs",
                    f"{key}: a transfer to Mono Labs is a related-party transfer")
        else:
            require(sum(int(s["amount"]) for s in record["sources"]) == amount, f"{key}: source total mismatch")
        if kind == "expenditure":
            fund, recipient = accounts[record["fund"]], record["expenditure"]["recipient"]
            require(record["expenditure"]["category"] in {c["id"] for c in fund["categories"]},
                    f"{key}: not a category of the {fund['label']}")
            if recipient["type"] == "address":
                address(recipient["value"], "ice", examples)
            require(record["relationship"] == GROUPS.get(recipient["value"], record["relationship"]),
                    f"{key}: recipient and relationship disagree")
        for source in record["sources"]:
            origin = records.get(source["record"])
            require(origin is not None and origin["fund"] == record["fund"],
                    f"{key}: source is not a record of this fund")
            step = origin["kind"] + (f" to {origin['transfer']['destination']}" if origin["transfer"] else "")
            require(step in SOURCES[kind], f"{key}: {kind} cannot draw on {step}")
            if step == "transfer to payee":
                require(origin["relationship"] == record["relationship"], f"{key}: relationship differs from the transfer")
                if recipient["type"] == "address":
                    received = {r["address"]: int(r["amount"]) for r in origin["transfer"]["recipients"]}
                    require(recipient["value"] in received, f"{key}: the transfer did not pay this address")
                    named[source["record"], recipient["value"]] += int(source["amount"])
                    require(named[source["record"], recipient["value"]] <= received[recipient["value"]],
                            f"{key}: the transfer paid this address less")
            require(instant(origin["at"]) <= instant(record["at"]), f"{key}: source is later than the record")
            used[source["record"]] += int(source["amount"])
    for key, total in used.items():
        require(total <= int(records[key]["amount"]), f"{key}: later records use more ROOT than it holds")
    return used


def check_summaries(summaries, records, used, mainnet_at):
    """Compare each summary with all records of its quarter and with the summary before it."""
    for fund in PREFIXES:
        period, height, balance = None, 0, 0
        for key in sorted(key for key, summary in summaries.items() if summary["fund"] == fund):
            summary = summaries[key]
            expected = following(period) if period else quarter(mainnet_at)
            period = key.split("-", 1)[1]
            require(period == expected, f"{key}: the next summary covers {expected}")
            require(quarter(summary["prepared_at"]) > period, f"{key}: the quarter has not ended")
            counted = {name: record for name, record in records.items()
                       if record["fund"] == fund and quarter(record["at"]) == period}
            for field, value in totals(counted).items():
                require(summary[field] == value, f"{key}: {field} must be {json.dumps(value)}")
            require(summary["last_height"] > height, f"{key}: last_height must grow")
            for name, record in counted.items():
                if record["kind"] == "transfer":
                    require(height < record["transfer"]["height"] <= summary["last_height"],
                            f"{name}: height lies outside {key}")
                    require(record["transfer"]["destination"] != "payee" or used[name] == int(record["amount"]),
                            f"{name}: a payment needs expenditure records for its full amount")
            height = summary["last_height"]
            require(int(summary["opening_balance"]) == balance, f"{key}: opening balance must be {balance}")
            balance += sum(int(summary[field]) for field in ("block_rewards", "other_received"))
            balance -= sum(int(summary[field]) for field in ("transferred", "fees", "other_fees"))
            require(int(summary["closing_balance"]) == balance, f"{key}: closing balance must be {balance}")
            require(summary["note"] or summary["other_received"] == summary["other_fees"] == "0",
                    f"{key}: other_received and other_fees need a note")


def validate_data(funds, config, data, examples=False):
    accounts = {fund["id"]: fund for fund in funds["funds"]}
    require(set(accounts) == set(PREFIXES), "the two funds are development and ecosystem")
    for fund in accounts.values():
        if fund["address"]:
            address(fund["address"], "ice", examples)
    published = [account["address"] for account in config["pools"] + funds["funds"] if account["address"]]
    require(len(published) == len(set(published)), "pool and fund accounts must be distinct")
    for item in [item for items in data.values() for item in items.values()]:
        require(config["mainnet_at"] and accounts[item["fund"]]["address"],
                f"{item['id']}: records need the published mainnet time and fund address")
        require(item["id"].startswith(PREFIXES[item["fund"]] + "-"), f"{item['id']}: id and fund disagree")
    records = {key: record for key, record in newest(data["funds/records"]).items() if not record["cancelled"]}
    used = check_records(accounts, records, config["mainnet_at"], set(published), examples)
    check_summaries(newest(data["funds/summaries"]), records, used, config["mainnet_at"])


def validate(root, examples=False):
    config = load(root / ("tests/example-config.json" if examples else "config.json"))
    check(config, load(root / "schemas/config.schema.json"), "config")
    funds = load(root / ("tests/example-funds.json" if examples else "funds/funds.json"))
    check(funds, load(root / "schemas/fund.schema.json"), "funds")
    data = read_records(root, examples, KINDS)
    validate_data(funds, config, data, examples)
    return data, funds, config


def history(root, base, data, funds):
    """Records and summaries are append-only. A published fund address never changes."""
    require(re.fullmatch(r"[0-9a-f]{40}", base) is not None, "base must be a full commit hash")
    paths = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", base, "funds/"], cwd=root, text=True)
    for path in map(Path, paths.splitlines()):
        folder = path.parent.as_posix()
        if path.suffix != ".json" or folder not in {"funds", *KINDS}:
            continue
        old = json.loads(subprocess.check_output(["git", "show", f"{base}:{path.as_posix()}"], cwd=root, text=True))
        if folder in KINDS:
            require(data[folder].get(path.stem) == old, f"{path.stem}: a merged record cannot change or disappear")
        else:
            current = {fund["id"]: fund["address"] for fund in funds["funds"]}
            for fund in old["funds"]:
                require(fund["address"] in (None, current[fund["id"]]), f"{fund['label']}: published address changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--examples", action="store_true")
    parser.add_argument("--base", help="compare merged records with this commit hash")
    args = parser.parse_args()
    try:
        data, funds, _ = validate(args.root, args.examples)
        if args.base:
            history(args.root, args.base, data, funds)
        count = sum(map(len, data.values()))
        print(f"Validated {len(funds['funds'])} funds and {count} {'example' if args.examples else 'live'} records.")
    except (Invalid, ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        print(f"Validation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
