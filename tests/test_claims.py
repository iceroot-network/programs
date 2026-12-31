"""Run the collector against local public-issue fixtures only."""

import copy
import io
import json
import re
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_lifecycle import REPO, Source, item
from bot import collect_links, main, notify_sources, prepare_statement, record_notifications, scan
from schema import Invalid, instant, load
from support import blank_live
from validate import history, validate, validate_data

LINK = load(REPO / "bindings/examples/LINK-9999999998-0001.json")
USER = LINK["github_user_id"]


def link(number, posted):
    payload = {k: LINK[k] for k in ("testnet_address", "signed_at", "message", "public_key", "signature")}
    return {"id": number, "user": {"id": USER}, "created_at": posted, "updated_at": posted,
            "html_url": f"https://github.com/iceroot-network/example/pull/{number}#issuecomment-{number}",
            "body": "/bounty link\n" + json.dumps(payload)}


class Issues(Source):
    def __init__(self, numbers):
        super().__init__("2030-01-01T00:00:00Z")
        self.items = {n: item(n, "2030-01-01T00:00:00Z", USER) for n in numbers}

    def pages(self, path, **query):
        if path == "/orgs/iceroot-network/repos":
            return [{"full_name": "iceroot-network/example", "private": False}]
        if path.endswith("/issues"):
            return [issue for issue, _, _ in self.items.values()]
        number = int(path.split("/")[-2])
        return self.items[number][1 if path.endswith("/comments") else 2]


class CollectedClaims(unittest.TestCase):
    def setUp(self):
        self.schemas = {folder: load(REPO / "schemas" / f"{kind}.schema.json")
                        for folder, kind in (("entries", "entry"), ("bounties", "bounty"), ("bindings", "binding"))}
        self.data, self.config = blank_live(REPO)
        self.config["maintainer_ids"] = [42]

    def test_statement_time_precedes_the_comment_scan(self):
        class SlowIssues(Issues):
            writable = False

            def pages(self, path, **query):
                if path.endswith("/comments"):
                    clock.now.return_value = instant("2030-02-01T00:40:00Z")
                return super().pages(path, **query)

        with tempfile.TemporaryDirectory() as folder, patch("bot.datetime") as clock, \
                patch("bot.GitHub", return_value=SlowIssues((1,))), \
                patch("bot.validate", return_value=(self.data, self.config)), \
                patch("sys.argv", ["bot.py", "--month", "2030-01", "--output", folder]), redirect_stdout(io.StringIO()):
            clock.now.return_value = instant("2030-02-01T00:37:00Z")
            self.assertEqual(main(), 0)
            statement = load(Path(folder) / "statements/MONTH-2030-01.json")
            self.assertIn("DEV-0001", self.data["entries"])
            self.assertEqual(statement["prepared_at"], "2030-02-01T00:37:00Z")

    def test_deleted_accounts_do_not_stop_the_scan(self):
        issues = Issues((1, 2, 3, 4))
        issues.items[1][0].update(user=None, labels=[], pull_request={"merged_at": issues.merged_at})
        issues.items[2][0]["user"] = None
        issues.items[3][2][0]["actor"] = None
        notes = scan(issues, self.data, self.config, self.schemas)
        self.assertTrue(any("/pull/1: review whether" in note for note in notes))
        self.assertTrue(any("/pull/3: exactly one trusted" in note for note in notes))
        self.assertEqual([b["source"] for b in self.data["bounties"].values()], [issues.items[4][0]["html_url"]])

    def test_malformed_items_do_not_stop_the_scan(self):
        issues = Issues((1, 2, 3, 4))
        issues.items[1][0]["labels"] = [None]
        issues.items[2][2].append(None)
        del issues.items[3][0]["html_url"]
        notes = scan(issues, self.data, self.config, self.schemas)
        self.assertEqual(len(notes), 3)
        self.assertEqual([b["source"] for b in self.data["bounties"].values()], [issues.items[4][0]["html_url"]])

    def test_issue_order_and_preexisting_claims(self):
        for order in ((1, 2), (2, 1)):
            for existing in (False, True):
                with self.subTest(order=order, existing=existing):
                    data = copy.deepcopy(self.data)
                    issues = Issues(order)
                    if existing:
                        self.assertEqual(scan(issues, data, self.config, self.schemas), [])
                    for n in order:
                        post = link(n, f"2030-01-0{n + 1}T11:00:00Z")
                        issues.items[n][1].extend([post, post])
                    self.assertEqual(scan(issues, data, self.config, self.schemas), [])
                    self.assertEqual(len({b["source"] for b in data["bounties"].values()}), 2)
                    self.assertEqual(len(data["entries"]), 2)
                    first, last = data["bindings"].values()
                    self.assertEqual([first["posted_at"], last["posted_at"]],
                                     ["2030-01-02T11:00:00Z", "2030-01-03T11:00:00Z"])
                    self.assertEqual([first["effective_at"], last["effective_at"]],
                                     ["2030-01-09T11:00:00Z", "2030-01-10T11:00:00Z"])
                    self.assertEqual((first["previous"], last["previous"]), (None, first["id"]))
                    validate_data(data, self.config)
                    snapshot = copy.deepcopy(data)
                    self.assertEqual(scan(issues, data, self.config, self.schemas), [])
                    self.assertEqual(data, snapshot)

    def test_conflicting_and_invalid_posts_do_not_drop_claims_or_rewrite_history(self):
        issues = Issues((2, 1))
        for n in (1, 2):
            issues.items[n][1].append(link(n, "2030-01-02T00:00:00Z"))
        malformed = link(3, "2030-01-03T00:00:00Z")
        malformed["body"] = malformed["body"].replace("IceRoot", "Changed")
        issues.items[1][1].extend([malformed, link(4, "2030-01-04T00:00:00Z")])
        notes = scan(issues, self.data, self.config, self.schemas)
        self.assertEqual(sum("conflicting link time" in n for n in notes), 2)
        self.assertTrue(any("signed message" in n for n in notes))
        self.assertEqual(len(self.data["entries"]), 2)
        self.assertEqual(len(self.data["bindings"]), 1)
        snapshot = copy.deepcopy(self.data)
        issues.items[2][1].append(link(5, "2030-01-01T00:00:00Z"))
        self.assertTrue(scan(issues, self.data, self.config, self.schemas))
        self.assertEqual(self.data, snapshot)

    def test_claim_comment_cannot_be_reused_on_another_issue(self):
        issues = Issues((1, 2))
        issues.items[2][1][0]["html_url"] = issues.items[1][1][0]["html_url"]
        notes = scan(issues, self.data, self.config, self.schemas)
        self.assertTrue(any("claim comment already recorded" in note for note in notes))
        self.assertEqual(len(self.data["entries"]), 1)

    def test_renamed_item_keeps_its_claim_and_collects_new_links(self):
        issues = Issues((1,))
        self.assertEqual(scan(issues, self.data, self.config, self.schemas), [])
        original = copy.deepcopy(self.data["bounties"])
        issue, comments, _ = issues.items[1]
        post = link(12, "2030-01-02T00:00:00Z")
        comments.append(post)
        for item in (issue, comments[0], post):
            item["html_url"] = item["html_url"].replace("/example/", "/renamed/")
        self.assertEqual(scan(issues, self.data, self.config, self.schemas), [])
        self.assertEqual(self.data["bounties"], original)
        self.assertEqual(list(self.data["entries"]), ["DEV-0001"])
        self.assertEqual([b["post_url"] for b in self.data["bindings"].values()], [post["html_url"]])

    def test_renamed_link_post_is_seen_once(self):
        post = link(7, "2030-01-03T00:00:00Z")
        renamed = dict(post, html_url=post["html_url"].replace("/example/", "/renamed/"))
        notes = []
        collect_links([post, renamed], self.data, notes)
        collect_links([renamed], self.data, notes)
        self.assertEqual(notes, [])
        self.assertEqual([b["post_url"] for b in self.data["bindings"].values()], [post["html_url"]])

    def test_same_claim_number_cannot_reserve_two_items_in_one_scan(self):
        issues = Issues((1, 2))
        claim = issues.items[1][1][0]
        issues.items[2][1][0]["html_url"] = claim["html_url"].replace("/example/", "/renamed/")
        notes = scan(issues, self.data, self.config, self.schemas)
        self.assertTrue(any("claim comment already recorded" in note for note in notes))
        self.assertEqual(len(self.data["bounties"]), 1)

    def test_cancelled_proposal_survives_team_join_and_offline_close(self):
        issues = Issues((1,))
        self.assertEqual(scan(issues, self.data, self.config, self.schemas), [])
        entry = self.data["entries"]["DEV-0001"]
        self.assertIsNone(entry["approval"])
        self.config["team_ids"] = [USER]
        for state in ("proposed", "queued"):
            entry["status"] = state
            with self.assertRaisesRegex(Invalid, "team members cannot earn"):
                validate_data(self.data, self.config)
        entry.update(status="cancelled", budget_period=None)
        self.data["programs"]["DEV"].update(budget="0", yearly_cap="0")
        validate_data(self.data, self.config)
        notes = scan(Issues((1, 2)), self.data, self.config, self.schemas)
        self.assertTrue(any("team members cannot earn" in n for n in notes))
        self.assertEqual(list(self.data["entries"]), ["DEV-0001"])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copytree(REPO / "schemas", root / "schemas")
            (root / "config.json").write_text(json.dumps(self.config))
            for kind, records in self.data.items():
                (root / kind).mkdir()
                for key, record in records.items():
                    (root / kind / f"{key}.json").write_text(json.dumps(record))
            with patch("sys.argv", ["bot.py", "--offline", "--root", folder, "--output", str(root / "out")]), \
                    patch("bot.urlopen", side_effect=AssertionError), redirect_stdout(io.StringIO()):
                self.assertEqual(main(), 0)
            self.assertFalse(load(root / "out/review.json")["updates"])
        prepare_statement(self.data, self.config, "2030-01", "2030-02-01T00:37:00Z")
        statement = self.data["statements"]["MONTH-2030-01"]
        self.assertEqual((statement["earned_entries"], statement["transactions"]), ([], []))
        entry = self.data["entries"]["DEV-0001"]
        before = json.dumps(entry)
        with patch("validate.subprocess.check_output", side_effect=["entries/DEV-0001.json\n", before] * 2):
            history(REPO, "a" * 40, self.data)
            entry["status"] = "proposed"
            with self.assertRaisesRegex(Invalid, "cancelled entry changed"):
                history(REPO, "a" * 40, self.data)

    def test_documented_claim_and_signed_link_on_two_scans(self):
        def template(path, command):
            text = (REPO / path).read_text()
            return re.search(r"```text\n(" + re.escape(command) + r".*?)\n```", text, re.S).group(1)

        issues = Issues((1,))
        issue, comments, events = issues.items[1]
        del issue["pull_request"]
        issue.update(created_at="2029-12-26T00:00:00Z", closed_at="2029-12-27T00:00:00Z",
                     html_url="https://github.com/iceroot-network/example/issues/1")
        issue["labels"][0]["name"] = "bounty: confirmed bug"
        claim, approval = comments
        claim.update(body=template("BOT.md", "/bounty claim"), id=9, updated_at="2030-01-01T00:01:00Z",
                     html_url=issue["html_url"] + "#issuecomment-9")
        approval["body"] = template("BOT.md", "/bounty approve").replace(
            "<uid>", str(USER)).replace("<comment_id>", "9").replace("<digest>", "bf0eb7cff980e619")
        message = template("bindings/README.md", "IceRoot GitHub link v1")
        self.assertEqual(message.replace("<numeric id>", str(USER)).replace(
            "<testnet address>", LINK["testnet_address"]).replace("<YYYY-MM-DDTHH:MM:SSZ>", LINK["signed_at"]),
            LINK["message"])
        command, fields = template("bindings/README.md", "/bounty link").split("\n")
        post = link(12, "2030-01-02T00:00:00Z")
        post.update(html_url=issue["html_url"] + "#issuecomment-12",
                    body=command + "\n" + json.dumps({k: LINK[k] for k in json.loads(fields)}))
        comments.append(post)
        for maintainers in ([], [42]):
            notes = scan(issues, self.data, dict(self.config, maintainer_ids=maintainers), self.schemas)
            self.assertTrue(notes)
            self.assertFalse(self.data["entries"] or self.data["bindings"])
        approval["created_at"] = approval["updated_at"] = "2030-01-01T00:02:00Z"
        self.assertEqual(scan(issues, self.data, self.config, self.schemas), [])
        self.assertEqual(list(self.data["entries"]), ["BUG-0001"])
        self.assertEqual(self.data["entries"]["BUG-0001"]["status"], "proposed")
        self.assertEqual(list(self.data["bindings"]), ["LINK-9999999998-0001"])
        binding = self.data["bindings"]["LINK-9999999998-0001"]
        self.assertEqual((binding["status"], binding["effective_at"]), ("pending", "2030-01-09T00:00:00Z"))
        self.assertEqual(binding["signature"], LINK["signature"])
        first = copy.deepcopy(self.data)
        self.assertEqual(scan(issues, self.data, self.config, self.schemas), [])
        self.assertEqual(self.data, first)

    def test_cancellation_retires_only_the_waiting_label_once(self):
        issues = Issues((1,))
        self.assertEqual(scan(issues, self.data, self.config, self.schemas), [])
        entry = self.data["entries"]["DEV-0001"]
        entry.update(status="earned", approval={"pull_request": "https://example.com/approval",
                                                "at": "2030-01-02T00:00:00Z"})
        self.assertEqual(record_notifications(self.data)[0]["label"], "bounty: awaiting binding")
        entry.update(status="cancelled", budget_period=None)
        validate_data(self.data, self.config)
        before = copy.deepcopy(self.data)

        class Labels:
            writable = True

            def __init__(self):
                self.labels = {"bounty: awaiting binding", "enhancement", "bounty: approved"}
                self.writes = []

            def request(self, path, method="GET", body=None):
                if method == "GET":
                    return {"private": False, "labels": [{"name": name} for name in self.labels]}
                self.writes.append((path, method))
                if method == "DELETE" and path.endswith("/labels/bounty%3A%20awaiting%20binding"):
                    self.labels.remove("bounty: awaiting binding")

        api = Labels()
        for _ in range(2):
            notices = record_notifications(self.data)
            self.assertEqual(notices, [{"source": issues.items[1][0]["html_url"],
                                        "retire_label": "bounty: awaiting binding"}])
            self.assertEqual(notify_sources(api, notices), 0)
            self.assertEqual(api.labels, {"enhancement", "bounty: approved"})
            self.assertEqual(api.writes, [("/repos/iceroot-network/example/issues/1/labels/bounty%3A%20awaiting%20binding",
                                           "DELETE")])
            self.assertEqual(self.data, before)
