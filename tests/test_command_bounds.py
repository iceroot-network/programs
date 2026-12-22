"""Comment commands and record files with hostile JSON must be rejected as invalid, never crash the run."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import bot
from bot import approved_claim, command, scan
from schema import Invalid, load
from test_claims import Issues, link, USER
from test_lifecycle import REPO, item
from validate import validate
from support import blank_live

PREFIXES = ("/bounty claim", "/bounty link")


def post(number, user, body):
    return {"id": number, "user": {"id": user}, "created_at": "2030-01-01T00:00:00Z", "updated_at": "2030-01-01T00:00:00Z",
            "html_url": f"https://github.com/iceroot-network/example/pull/{number}#issuecomment-{number}", "body": body}


def refused(note):
    """Nested input fails as a parser error or, where the parser copes, as a value that is no object."""
    return any(text in note for text in ("invalid command JSON", "too large", "must contain a JSON object"))


class CommandBounds(unittest.TestCase):
    def test_duplicate_keys_are_invalid(self):
        for prefix, text in (("/bounty claim", '{"related_party":true,"related_party":false}'),
                             ("/bounty link", '{"message":"a","message":"b"}')):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(Invalid, "duplicate JSON key"):
                command(post(1, 1, f"{prefix}\n{text}"), prefix)

    def test_claim_text_limits(self):
        payload = {"related_party": True, "relationship": "x" * 2000, "team_member": False, "advisory": None}
        bot.claim_declaration(payload)
        for field in ("relationship", "advisory"):
            with self.subTest(field=field), self.assertRaisesRegex(Invalid, field):
                bot.claim_declaration({**payload, field: "x" * 2001})

    def test_link_text_limits(self):
        for field, limit in (("testnet_address", 2000), ("message", 2000), ("public_key", 8192), ("signature", 16384)):
            text = json.dumps({field: "x" * (limit + 1)})
            with self.subTest(field=field), self.assertRaisesRegex(Invalid, field):
                command(post(1, 1, "/bounty link\n" + text), "/bounty link")

    def test_deeply_nested_json_is_invalid(self):
        for prefix in PREFIXES:
            for depth in (1500, 10000):
                for name, text in (("balanced", "[" * depth + "]" * depth), ("unclosed", "[" * depth),
                                   ("object", '{"a":' * depth)):
                    with self.subTest(prefix=prefix, depth=depth, shape=name):
                        with self.assertRaises(Invalid):
                            command(post(1, 1, f"{prefix}\n{text}"), prefix)

    def test_recursion_failure_in_the_parser_is_invalid(self):
        for prefix in PREFIXES:
            with self.subTest(prefix=prefix), patch.object(bot.json, "loads", side_effect=RecursionError):
                with self.assertRaisesRegex(Invalid, "invalid command JSON"):
                    command(post(1, 1, f"{prefix}\n[]"), prefix)

    def test_oversize_body_is_invalid_before_parsing(self):
        for prefix in PREFIXES:
            for text in ("[" * 60000, '{"a":"' + "x" * 50000 + '"}'):
                with self.subTest(prefix=prefix, size=len(text)), patch.object(bot.json, "loads", side_effect=AssertionError):
                    with self.assertRaisesRegex(Invalid, "too large"):
                        command(post(1, 1, f"{prefix}\n{text}"), prefix)

    def test_largest_legitimate_link_payload_is_accepted(self):
        payload = {"testnet_address": "tice1" + "q" * 58, "signed_at": "2030-01-01T00:00:00Z",
                   "message": "m" * 2000, "public_key": "k" * 8192, "signature": "s" * 16384}
        self.assertEqual(command(post(1, 1, "/bounty link\r\n" + json.dumps(payload)), "/bounty link"), payload)

    def test_other_text_is_not_a_command(self):
        self.assertIsNone(command(post(1, 1, "x" * 100000), "/bounty claim"))
        self.assertIsNone(command(post(1, 1, "/bounty claim"), "/bounty claim"))

    def test_null_body_is_not_a_command(self):
        self.assertIsNone(command(post(1, 1, None), "/bounty claim"))

    def test_nested_record_file_is_invalid(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.json"
            for text in ("[" * 200000 + "]" * 200000, "[" * 60000):
                path.write_text(text, encoding="utf-8")
                # Where the parser has stack to spare, an unclosed array fails as a syntax error instead;
                # both are ValueErrors that the validator reports as a normal failure.
                with self.subTest(size=len(text)), self.assertRaises(ValueError):
                    load(path)


class Participants(unittest.TestCase):
    def setUp(self):
        self.schemas = {folder: load(REPO / "schemas" / f"{kind}.schema.json")
                        for folder, kind in (("entries", "entry"), ("bounties", "bounty"), ("bindings", "binding"))}
        self.data, self.config = blank_live(REPO)
        self.config["maintainer_ids"] = [42]

    def test_hostile_claim_does_not_block_the_approved_claim(self):
        issue, comments, events = item(1, "2030-01-01T00:00:00Z", USER)
        bombs = [post(7, 456, "/bounty claim\n" + "[" * 10000 + "]" * 10000), post(8, 457, "/bounty claim\n" + "[" * 60000)]
        notes = []
        claim, payload = approved_claim(bombs + comments, [42], USER, False, notes)
        self.assertEqual((claim["id"], payload["team_member"]), (100, False))
        self.assertEqual(len(notes), 2)
        self.assertTrue(all(refused(n) for n in notes))

    def test_scan_goes_on_to_the_other_issues(self):
        issues = Issues((1, 2))
        for n in (1, 2):
            issues.items[n][1].insert(0, post(900 + n, 456, "/bounty claim\n" + "[" * 10000 + "]" * 10000))
            issues.items[n][1].append(post(910 + n, 456, "/bounty link\n" + "[" * 60000))
            issues.items[n][1].append(post(920 + n, 456, "/bounty link\n" + "[" * 10000 + "]" * 10000))
        issues.items[2][1].append(link(5, "2030-01-03T11:00:00Z"))
        notes = scan(issues, self.data, self.config, self.schemas)
        self.assertEqual(len(self.data["entries"]), 2)
        self.assertEqual(len(self.data["bindings"]), 1)
        self.assertEqual(sum("too large" in n for n in notes), 2)
        self.assertEqual(sum(refused(n) for n in notes), 6)


if __name__ == "__main__":
    unittest.main()
