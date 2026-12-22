#!/usr/bin/env python3
"""Export approved unsigned instructions or prepare a draft genesis manifest."""

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from schema import Invalid, instant, require
from validate import binding_hold, budget_period, manifest_hash, reserved_for_statement, validate, validate_data


def export_statement(data, config, key, now, held=None):
    """Unsigned instructions for the entries of an approved statement that are still unpaid.
    Report binding holds separately from the unsigned instructions and skip settled rows."""
    require(key in data["statements"], "unknown statement")
    statement = data["statements"][key]
    require(statement["status"] == "approved" and statement["approval"], "statement must be approved before export")
    require(instant(statement["approval"]["at"]) <= instant(now), "statement approval is in the future")
    outstanding, holds = [], []
    for tx in statement["transactions"]:
        entry = data["entries"][tx["entry"]]
        if entry["status"] == "paid":
            continue
        require(entry["status"] == "approved", "entry has already settled or lost approval")
        require(reserved_for_statement(config, entry, statement["prepared_at"]),
                "statement payment uses the wrong yearly budget period")
        require(budget_period(config, instant(now)) == budget_period(config, instant(statement["approval"]["at"])),
                "yearly budget period changed; review before export")
        reason = binding_hold(data, config, entry, now)
        if reason:
            holds.append({"entry": tx["entry"], "reason": reason})
        else:
            outstanding.append(copy.deepcopy(tx))
    if held is not None:
        held.extend(holds)
    if not outstanding and holds:
        raise Invalid("all outstanding transfers held: " + ", ".join(
            f"{h['entry']} ({h['reason']})" for h in holds))
    require(outstanding, "every transfer of this statement is already settled")
    return {"format": "iceroot-unsigned-payments-v1", "statement": key, "transactions": outstanding}


def genesis_manifest(data, config, key, cutoff, deferred=None, examples=False, excluded=None):
    """Preview timely credits, separating late approvals and binding exclusions for review."""
    require(not data["genesis"], "a genesis manifest already exists; review it instead of replacing it")
    result = {"schema_version": 1, "example": False, "id": key, "status": "draft", "cutoff": cutoff,
              "credits": [], "sha256": ""}
    for entry in sorted(data["entries"].values(), key=lambda e: e["id"]):
        if entry["status"] != "bound" or entry["budget_period"] != "pre-mainnet":
            continue
        if instant(entry["approval"]["at"]) > instant(cutoff):
            if deferred is not None:
                deferred.append(entry["id"])
            continue
        reason = "binding missing" if not entry["binding"] else (
            binding_hold(data, config, entry, cutoff)
            or (config["mainnet_at"] and binding_hold(data, config, entry, config["mainnet_at"])))
        if reason:
            if excluded is not None:
                excluded.append({"entry": entry["id"], "reason": reason})
            continue
        result["credits"].append({"entry": entry["id"], "pool": data["programs"][entry["program"]]["pool"],
                                  "recipients": entry["payment"]["recipients"], "amount": entry["amount"],
                                  "fingerprint": entry["fingerprint"]})
    result["sha256"] = manifest_hash(result)
    candidate = copy.deepcopy(data)
    candidate["genesis"][key] = result
    validate_data(candidate, config, examples)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--statement")
    group.add_argument("--genesis", help="new manifest id, for example GENESIS-MAINNET")
    parser.add_argument("--cutoff", help="published UTC genesis credit cutoff")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        data, config = validate(args.root)
        if args.statement:
            held = []
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            result = export_statement(data, config, args.statement, now, held)
            print("Ready: " + ", ".join(tx["entry"] for tx in result["transactions"]))
            for row in held:
                print(f"Held {row['entry']} in {args.statement}: {row['reason']}")
        else:
            require(args.cutoff is not None, "genesis preparation needs a cutoff")
            from schema import check, load
            deferred, excluded = [], []
            result = genesis_manifest(data, config, args.genesis, args.cutoff, deferred, excluded=excluded)
            check(result, load(args.root / "schemas/genesis.schema.json"))
            print("Retained: " + (", ".join(c["entry"] for c in result["credits"]) or "none"))
            print("Deferred (approved after the cutoff): " + (", ".join(deferred) or "none"))
            for row in excluded:
                print(f"Excluded {row['entry']} at {args.cutoff}: {row['reason']}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
            handle.write("\n")
        if args.statement:
            skipped = len(data["statements"][args.statement]["transactions"]) - len(result["transactions"]) - len(held)
            print(f"Skipped {skipped} transfer(s) already settled." if skipped else "No transfer was settled yet.")
        print("Prepared unsigned instructions for review.")
        return 0
    except (Invalid, OSError, ValueError, KeyError) as error:
        print(f"Preparation stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
