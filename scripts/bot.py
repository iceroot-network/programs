#!/usr/bin/env python3
"""Read public bounty activity and propose reviewable records. Never sign or pay."""

import argparse
import copy
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from schema import Invalid, check, instant, load, loads, require
from validate import (ROOT, binding_hold, budget_period, failed_review, mainnet_live, month_end, rates_at,
                      recognition_month, reserved_for_statement, validate, validate_data)

LABELS = {"bounty: critical": "critical", "bounty: high": "high", "bounty: medium": "medium", "bounty: low": "low",
          "bounty: confirmed bug": "bug", "bounty: tier 1": "tier-1", "bounty: tier 2": "tier-2",
          "bounty: tier 3": "tier-3", "bounty: posted": "posted", "bounty: credit": "credit", "bounty: none": "none"}
# Private reports can be filed through the organisation's .github repository, so a
# published advisory may live there instead of in the affected repository.
ADVISORY_FALLBACK = "iceroot-network/.github"


class Upstream(OSError):
    """GitHub could not answer (outage, rate limit, refused token). Unlike a finding about one
    contribution, it stops the run, so a partial scan is never taken for a complete one."""


class GitHub:
    def __init__(self, token="", writable=False):
        self.token = token
        self.writable = bool(token and writable)

    def request(self, path, method="GET", body=None):
        require(path.startswith("/") and not path.startswith("//"), "API path must be relative")
        require(method == "GET" or self.writable, "bot is read-only without PROGRAMS_BOT_TOKEN")
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "iceroot-programs"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request("https://api.github.com" + path, method=method, headers=headers,
                          data=json.dumps(body).encode() if body is not None else None)
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            message = f"GitHub API {method} {path.split('?')[0]} returned {error.code}"
            error.close()
            if error.code in {404, 410, 451}:  # the item is not there: an answer, not an outage
                raise Invalid(message) from None
            raise Upstream(message) from None

    def pages(self, path, **query):
        for page in range(1, 10001):
            rows = self.request(path + "?" + urlencode({**query, "per_page": 100, "page": page}))
            require(isinstance(rows, list), "unexpected paginated response")
            yield from rows
            if len(rows) < 100:
                return
        raise Invalid("pagination limit reached; refusing a partial snapshot")


def trusted_label(issue, events, label, maintainers):
    if label not in {x["name"] for x in issue["labels"]}:
        return False
    changes = [e for e in events if e.get("event") in {"labeled", "unlabeled"}
               and (e.get("label") or {}).get("name") == label]
    changes.sort(key=lambda e: (e["created_at"], e["id"]))
    return bool(changes and changes[-1]["event"] == "labeled"
                and (changes[-1].get("actor") or {}).get("id") in maintainers)


# A claim or link payload is a flat object. The largest legitimate one is a link with every field at its
# schema maximum: message 2,000, public key 8,192 and signature 16,384 characters, about 27 KB, plus
# JSON escaping. Anything longer than this is not a command and is never handed to the parser.
MAX_COMMAND_CHARS = 40 * 1024
LINK_FIELDS = {"testnet_address", "signed_at", "message", "public_key", "signature"}


def comment_body(comment):
    return (comment.get("body") or "").strip()


def approval_command(claim):
    digest = hashlib.sha256(comment_body(claim).encode("utf-8")).hexdigest()[:16]
    return f"/bounty approve {claim['user']['id']} {claim['id']} {digest}"


def command(comment, prefix):
    body = comment_body(comment)
    # The command line may end in LF or CRLF; the JSON after it is passed on untouched.
    match = re.match(re.escape(prefix) + r"\r?\n", body)
    if match is None:
        return None
    require(len(body) - match.end() <= MAX_COMMAND_CHARS, f"command in comment {comment['id']} is too large")
    try:
        result = loads(body[match.end():])
    except Invalid as error:
        raise Invalid(f"comment {comment['id']}: {error}") from None
    except (ValueError, TypeError, RecursionError):
        # Deeply nested input exhausts the parser's stack instead of failing as a syntax error.
        raise Invalid(f"invalid command JSON in comment {comment['id']}") from None
    require(isinstance(result, dict), "command must contain a JSON object")
    if prefix == "/bounty link":
        for field, limit in (("testnet_address", 2000), ("message", 2000), ("public_key", 8192), ("signature", 16384)):
            if field in result:
                require(isinstance(result[field], str) and 1 <= len(result[field]) <= limit, f"invalid {field}")
    return result


def claim_declaration(payload):
    require(set(payload) == {"related_party", "relationship", "team_member", "advisory"}, "unknown or missing claim fields")
    require(type(payload["related_party"]) is bool and type(payload["team_member"]) is bool,
            "claim declarations must be booleans")
    for field in ("relationship", "advisory"):
        value = payload[field]
        require(value is None or isinstance(value, str) and 1 <= len(value) <= 2000, f"invalid {field}")
    require(payload["related_party"] == bool(payload["relationship"] and payload["relationship"].strip()),
            "related-party relationship must be stated")
    require(not payload["team_member"], "team members cannot earn")


def approved_claim(comments, maintainers, item_author, security=False, diagnostics=None):
    """The one claim a maintainer approved. Another participant's malformed claim never blocks it:
    only the approved claim's declaration must be valid, and the others are reported separately."""
    claims = []
    for comment in comments:
        try:
            payload = command(comment, "/bounty claim")
        except Invalid as error:
            if diagnostics is not None:
                diagnostics.append(str(error))
            continue
        if payload is not None:
            claims.append((comment, payload))
    require(bool(claims), "claim comment missing")
    approved = []
    for comment, payload in claims:
        uid = comment["user"]["id"]
        if not security and uid != item_author:
            continue
        expected = approval_command(comment)
        if not any(c["user"]["id"] in maintainers and comment_body(c) == expected
                   and instant(c["created_at"]) > instant(comment["updated_at"]) for c in comments):
            try:
                claim_declaration(payload)
            except Invalid as error:
                if diagnostics is not None:
                    diagnostics.append(f"comment {comment['id']}: {error}")
            continue
        claim_declaration(payload)
        approved.append((comment, payload))
    require(len(approved) == 1, "exactly one current claim needs maintainer approval")
    return approved[0]


def published_advisory(api, repo, ghsa):
    errors = []
    for source in dict.fromkeys([repo, ADVISORY_FALLBACK]):
        try:
            return api.request(f"/repos/{source}/security-advisories/{ghsa}")
        except Invalid as error:
            errors.append(str(error))
    raise Invalid("advisory not found: " + "; ".join(errors))


def next_id(data, program):
    used = set(data["entries"]) | set(data["bounties"])
    numbers = [int(key.rsplit("-", 1)[1]) for key in used if key.startswith(program + "-")]
    return f"{program}-{max(numbers, default=0) + 1:04d}"


def review_item(api, repo, issue, comments, events, data, config, notes=None):
    """Verify the source once, without allocating an id or reserving a cap."""
    source = issue["html_url"]
    if any(b["source"] == source for b in data["bounties"].values()):
        return
    maintainers = config["maintainer_ids"]
    declared = [label["name"] for label in issue["labels"] if label["name"] in LABELS]
    require(len(declared) == 1, "conflicting or missing rating labels")
    ratings = [rating for label, rating in LABELS.items() if trusted_label(issue, events, label, maintainers)]
    require(len(ratings) == 1, "exactly one trusted severity or tier label required")
    rating = ratings[0]
    security = rating in {"critical", "high", "medium", "low"}
    kind = "security" if security else "bug" if rating == "bug" else "contribution"
    duplicate = trusted_label(issue, events, "bounty: duplicate", maintainers)
    claim, payload = approved_claim(comments, maintainers, issue["user"]["id"], security, notes)
    uid = claim["user"]["id"]
    require(uid not in config["team_ids"], "team members cannot earn")
    require(trusted_label(issue, events, "bounty: approved", maintainers) or duplicate,
            "maintainer acceptance label missing")
    if kind == "contribution" and rating not in {"posted", "credit", "none"}:
        require("pull_request" in issue, "contribution reward needs a merged pull request")
    accepted_at = None
    if "pull_request" in issue:
        pull = api.request(f"/repos/{repo}/pulls/{issue['number']}")
        require(pull.get("merged_at"), "pull request is not merged")
        accepted_at = pull["merged_at"]
    elif not security:
        require(issue["state"] == "closed", "bug or posted task must be closed as accepted")
        accepted_at = issue.get("closed_at")
    advisory = None
    rate_at = issue.get("created_at")
    if security:
        require(isinstance(payload["advisory"], str), "public advisory id required")
        require(re.fullmatch(r"GHSA-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}", payload["advisory"]), "invalid advisory id")
        public = published_advisory(api, repo, payload["advisory"])
        require(public.get("state") == "published" and public.get("published_at"), "advisory is not published")
        require(public.get("severity") == rating, "public advisory and label severity disagree")
        require(trusted_label(issue, events, "bounty: private report confirmed", maintainers), "private-first confirmation missing")
        # The public tracking issue can be opened long after private intake.
        rate_at = public.get("created_at")
        advisory = {"url": public["html_url"], "published_at": public["published_at"], "private_report_confirmed": True}
    else:
        require(payload["advisory"] is None, "nonsecurity claim cannot name an advisory")
        require(accepted_at, "missing merge or closure time")
    require(rate_at, "missing report or pull request arrival time")
    completed_at = [t for t in (accepted_at, advisory and advisory["published_at"]) if t]
    require(instant(rate_at) <= min(map(instant, completed_at)), "arrival postdates acceptance")
    # The claim and verified completion set recognition and cap priority, never the rate.
    when = max(claim["updated_at"], *completed_at)
    if rating == "posted":
        offers = [c for c in comments if c["user"]["id"] in maintainers
                  and re.fullmatch(r"/bounty offer [1-9][0-9]*", c.get("body", "").strip())
                  and c["created_at"] == c["updated_at"] and c["created_at"] < claim["created_at"]]
        require(len(offers) == 1, "posted task requires one unedited prior maintainer offer")
        amount = int(offers[0]["body"].strip().split()[-1]) * ROOT
        require(amount <= 12500 * ROOT, "posted amount exceeds cap")
    else:
        amount = rates_at(rate_at)[rating] * ROOT
    duplicate_of = None
    if duplicate:
        links = [c["body"].strip().split()[-1] for c in comments if c["user"]["id"] in maintainers
                 and re.fullmatch(r"/bounty duplicate https://github.com/iceroot-network/[^\s]+", c.get("body", "").strip())]
        require(len(links) == 1, "duplicate needs a maintainer reference")
        duplicate_of = links[0]
    return {"schema_version": 1, "example": False, "recorded_at": when, "rate_basis_at": rate_at,
            "source": source, "github_user_id": uid, "kind": kind, "rating": rating, "amount": str(amount),
            "status": "duplicate" if duplicate else "rejected" if rating == "none" else "accepted",
            "claim_url": claim["html_url"], "rating_evidence": source, "related_party": payload["related_party"],
            "relationship": payload["relationship"], "duplicate_of": duplicate_of, "advisory": advisory}


def propose_item(api, repo, issue, comments, events, data, config, notes=None):
    """Review and reserve one item outside a batch scan."""
    record = review_item(api, repo, issue, comments, events, data, config, notes)
    if record:
        reserve_item(record, repo, issue["number"], data, config, notes)


def reserve_item(record, repo, number, data, config, notes):
    source, kind, when = record["source"], record["kind"], record["recorded_at"]
    if any(b["source"] == source for b in data["bounties"].values()):
        return
    require(all(b["claim_url"] != record["claim_url"] for b in data["bounties"].values()),
            "claim comment already recorded for another source")
    program = {"security": "SEC", "bug": "BUG", "contribution": "DEV"}[kind]
    key = next_id(data, program)
    payable = int(record["amount"]) and record["status"] == "accepted"
    record = dict(record, id=key, entry=key if payable else None)
    data["bounties"][key] = record
    if record["entry"]:
        advisory = record["advisory"]
        entry = {"schema_version": 1, "example": False, "id": key, "program": program,
                 "title": f"Accepted {kind} item {repo}#{number}", "github_user_id": record["github_user_id"],
                 "amount": record["amount"], "earned_at": when, "budget_period": budget_period(config, instant(when)),
                 "status": "proposed", "related_party": record["related_party"], "relationship": record["relationship"],
                 "evidence": [source] + ([advisory["url"]] if advisory else []), "binding": None,
                 "payment": None, "fingerprint": None, "memo": None, "approval": None, "receipt": None}
        # Queue instead of reserving a yearly cap when the program no longer takes new rewards, or when
        # an older reward of the same pool is still waiting: those go first, promoted through review.
        reason = None
        if data["programs"][program]["status"] != "open":
            reason = f"program {program} is {data['programs'][program]['status']}"
        elif any(other["status"] == "queued" and other["earned_at"] <= when and
                 data["programs"][other["program"]]["pool"] == data["programs"][program]["pool"]
                 for other in data["entries"].values()):
            reason = "an older reward of the same pool is still queued"
        if reason:
            entry["status"], entry["budget_period"] = "queued", None
            if notes is not None:
                notes.append(f"{source}: queued for review, {reason}")
        data["entries"][key] = entry
        try:
            validate_data(data, config)
        except Invalid as error:
            if "cap exceeded" not in str(error):
                raise
            entry["status"], entry["budget_period"] = "queued", None
            validate_data(data, config)


def repeats(payload, posted, previous):
    """Whether a post only repeats the link its author had when it was posted, or one that failed its review.

    Judged by the time of the post: a repeat is never recorded, so every later scan reads it again.
    """
    earlier = [b for b in previous if b["posted_at"] <= posted]
    current = max((b for b in earlier if not failed_review(b)), key=lambda b: b["posted_at"], default=None)
    known = [b for b in earlier if failed_review(b) or
             (b is current and (b["revoked_at"] is None or instant(posted) < instant(b["revoked_at"])))]
    return any(all(b[field] == payload[field] for field in LINK_FIELDS) for b in known)


def collect_links(comments, data, notes=None, *, config=None, schema=None):
    """Append account history in public post order, independently of claim traversal."""
    staged = defaultdict(list)
    seen = {b["post_url"] for b in data["bindings"].values()}
    for comment in comments:
        try:
            payload = command(comment, "/bounty link")
            if payload is None or comment["html_url"] in seen:
                continue
            require(set(payload) == LINK_FIELDS, "unknown or missing link fields")
            require(comment["created_at"] == comment["updated_at"], "edited link post requires a new post")
            uid, posted = comment["user"]["id"], comment["created_at"]
            require(type(uid) is int and uid > 0, "missing numeric link author")
            require(instant(payload["signed_at"]) <= instant(posted), "signed time is after publication")
            staged[uid, posted].append((comment, payload))
            seen.add(comment["html_url"])
        except (Invalid, KeyError, TypeError) as error:
            if notes is not None:
                notes.append(f"comment {comment.get('id', '?')}: {error}")

    bindings = data["bindings"]
    for (uid, posted), posts in sorted(staged.items()):
        previous = [b for b in bindings.values() if b["github_user_id"] == uid]
        last = max(previous, key=lambda b: b["posted_at"], default=None)
        # The same signed link again, for example on the claimant's next item, changes nothing and must not
        # restart the wait. Neither does a repeat of a link that already failed its review.
        if len(posts) == 1 and repeats(posts[0][1], posted, previous):
            continue
        if len(posts) > 1 or (last and posted <= last["posted_at"]):
            if notes is not None:
                for comment, _ in posts:
                    notes.append(f"{comment['html_url']}: conflicting link time, review account history")
            continue
        comment, payload = posts[0]
        number = max((int(b["id"].split("-")[-1]) for b in previous), default=0) + 1
        key = f"LINK-{uid}-{number:04d}"
        try:
            binding = {"schema_version": 1, "example": False, "id": key, "github_user_id": uid,
                "previous": last["id"] if last else None, "posted_at": posted,
                "effective_at": (instant(posted) + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "post_url": comment["html_url"], "post_author_id": uid, **payload, "status": "pending",
                "verification": None, "mainnet": None, "revoked_at": None}
            if schema is not None:
                check(binding, schema)
            if config is not None:
                validate_data({**data, "bindings": {**bindings, key: binding}}, config)
            bindings[key] = binding
        except (Invalid, KeyError, TypeError, OverflowError) as error:
            if notes is not None:
                notes.append(f"{comment['html_url']}: {error}")


def scan(api, data, config, schemas, notifications=None):
    notes, link_posts, candidates = [], [], []
    for repository in api.pages("/orgs/iceroot-network/repos", type="public"):
        if repository.get("private") is not False or repository.get("archived") or repository.get("fork"):
            continue
        repo = repository["full_name"]
        if repo == "iceroot-network/solar-core-ref":
            continue
        require(re.fullmatch(r"iceroot-network/[A-Za-z0-9_.-]+", repo), "unexpected repository")
        for issue in api.pages(f"/repos/{repo}/issues", state="all", sort="created", direction="asc"):
            source, found = repo, []
            try:
                source = issue["html_url"]
                require(isinstance(source, str), "invalid issue URL")
                if issue.get("user") is None:
                    issue = dict(issue, user={"id": None})
                if (notifications is not None and "pull_request" in issue and issue.get("state") == "open"
                        and issue.get("author_association") == "FIRST_TIME_CONTRIBUTOR"):
                    notifications.append({"source": source, "marker": "welcome-v1",
                        "body": "Contribution rewards follow https://github.com/iceroot-network/programs. Read the claim and signed account-link steps before requesting a reward.", "label": None})
                if not any(label["name"].startswith("bounty:") for label in issue["labels"]):
                    merged = (issue.get("pull_request") or {}).get("merged_at")
                    if merged and issue["user"]["id"] not in config["team_ids"]:
                        found.append("review whether a bounty label is needed")
                    continue
                comments = list(api.pages(f"/repos/{repo}/issues/{issue['number']}/comments"))
                events = list(api.pages(f"/repos/{repo}/issues/{issue['number']}/events"))
                record = review_item(api, repo, issue, comments, events, data, config, found)
                links = [c for c in comments if (c.get("body") or "").lstrip().startswith("/bounty link")]
            except (Invalid, AttributeError, KeyError, TypeError, ValueError, OverflowError) as error:
                found.append(str(error))
                continue
            finally:
                notes.extend(f"{source}: {x}" for x in found)
            if record is None:
                # A previously recorded source can still acquire a new account link.
                link_posts.extend(links)
            else:
                candidates.append((record, repo, issue["number"], links))

    # Apply shared caps across the whole scan, independent of repository and issue order.
    candidates.sort(key=lambda item: (item[0]["recorded_at"], item[0]["source"]))
    for record, repo, number, links in candidates:
        candidate = copy.deepcopy(data)
        try:
            reserve_item(record, repo, number, candidate, config, notes)
            for folder in ("entries", "bounties", "bindings"):
                for value in candidate[folder].values():
                    check(value, schemas[folder])
            validate_data(candidate, config)
        except (Invalid, AttributeError, KeyError, TypeError, ValueError, OverflowError) as error:
            notes.append(f"{record['source']}: {error}")
            continue
        data.clear()
        data.update(candidate)
        link_posts.extend(links)
    if link_posts:
        collect_links(link_posts, data, notes, config=config, schema=schemas["bindings"])
    return notes


def record_notifications(data):
    result = []
    for bounty in data["bounties"].values():
        entry = data["entries"].get(bounty["entry"])
        if entry and entry["status"] == "cancelled":
            result.append({"source": bounty["source"], "retire_label": "bounty: awaiting binding"})
            continue
        if not entry or not entry["approval"] or entry["status"] in {"queued", "proposed"}:
            continue
        settled = entry["status"] in {"paid", "credited"}
        state = entry["status"]
        body = (f"Bounty {bounty['rating']}: {int(entry['amount']) // ROOT:,} ROOT. "
                f"Record: https://github.com/iceroot-network/programs/blob/prod/bounties/{entry['id']}.json. "
                f"Recorded status: {state}." + (" Bounty paid." if settled else " Payment requires the reviewed binding and payout process."))
        result.append({"source": bounty["source"], "marker": f"{entry['id']}-{state}", "body": body,
                       "label": "bounty: paid" if settled else "bounty: awaiting binding" if entry["payment"] is None else None,
                       # The older display label is retired once the reward has a binding or is settled.
                       "retire_label": "bounty: awaiting binding" if entry["payment"] is not None else None})
        for binding in data["bindings"].values():
            if binding["github_user_id"] == entry["github_user_id"] and binding["status"] == "pending":
                result.append({"source": bounty["source"], "marker": binding["id"], "label": None,
                    "body": f"A new account link is pending review: {binding['post_url']}. Its seven-day wait ends at {binding['effective_at']}. Review an unexpected change before any payment."})
    return result


def notify_sources(api, notifications):
    if not api.writable:
        return 0
    sent = 0
    for notification in notifications:
        match = re.fullmatch(r"https://github.com/(iceroot-network/[A-Za-z0-9_.-]+)/(?:issues|pull)/([1-9][0-9]*)", notification["source"])
        require(match is not None, "notification source is not a public organization issue")
        repo, number = match.groups()
        require(api.request(f"/repos/{repo}").get("private") is False, "source repository is no longer public")
        prefix = f"/repos/{repo}/issues/{number}"
        if notification.get("body"):
            marker = f"<!-- iceroot-programs:{notification['marker']} -->"
            comments = list(api.pages(prefix + "/comments"))
            # Matching the marker makes reruns idempotent. A copied marker can suppress a
            # courtesy notification, but cannot authorize a reward or payment.
            if not any(marker in c.get("body", "") for c in comments):
                api.request(prefix + "/comments", "POST", {"body": marker + "\n" + notification["body"]})
                sent += 1
        if notification.get("label") or notification.get("retire_label"):
            names = {label["name"] for label in api.request(prefix)["labels"]}
            if notification.get("label") and notification["label"] not in names:
                api.request(prefix + "/labels", "POST", {"labels": [notification["label"]]})
            retire = notification.get("retire_label")
            if retire and retire in names:
                api.request(prefix + "/labels/" + quote(retire, safe=""), "DELETE")
    return sent


def prepare_statement(data, config, month, prepared_at, notes=None):
    require(re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month), "invalid statement month")
    cutoff = month_end(month) + timedelta(seconds=1)
    require(instant(prepared_at) >= cutoff, "statement month has not ended")
    key = "MONTH-" + month
    existing = {tx["entry"]: s["id"] for s in data["statements"].values() for tx in s["transactions"]}
    if notes is not None:
        for entry_id, prior in sorted(existing.items()):
            entry = data["entries"][entry_id]
            if entry["status"] == "approved":
                reason = binding_hold(data, config, entry, prepared_at)
                state = f"held: {reason}" if reason else "outstanding, check statement approval and receipts"
                notes.append(f"{entry_id} reserved in {prior}, {state}")
    # Recognition and payment have independent histories. A receipt cannot fill an earnings gap.
    listed = {e for s in data["statements"].values() for e in s["earned_entries"]}
    credited = {c for s in data["statements"].values() for c in s["credit_only"]}
    entries = sorted(data["entries"].values(), key=lambda e: (e["earned_at"], e["id"]))
    earned = [e["id"] for e in entries if e["id"] not in listed and e["approval"]
              and e["status"] in {"earned", "bound", "approved", "paid", "credited"}
              and recognition_month(e) <= month]
    credits = sorted(b["id"] for b in data["bounties"].values() if b["id"] not in credited
                     and b["status"] == "accepted" and int(b["amount"]) == 0 and b["recorded_at"][:7] <= month)
    if key in data["statements"]:
        if notes is not None:
            for missing in earned + credits:
                notes.append(f"{key} closed with {missing} unlisted, review in the next statement")
        return
    genesis = {c["entry"] for g in data["genesis"].values() for c in g["credits"]}
    transactions = []
    live = mainnet_live(config, instant(prepared_at))
    for entry in entries:
        if not entry["approval"] or instant(entry["approval"]["at"]) >= cutoff:
            continue
        if (not live or entry["status"] != "approved" or entry["id"] in existing
                or entry["id"] in genesis):
            continue
        reason = binding_hold(data, config, entry, prepared_at)
        if reason:
            if notes is not None:
                notes.append(f"{entry['id']} held: {reason}")
            continue
        if not reserved_for_statement(config, entry, prepared_at):
            continue
        transactions.append({"entry": entry["id"], "pool": data["programs"][entry["program"]]["pool"],
                             **{k: entry[k] for k in ("payment", "fingerprint", "memo", "amount", "related_party")}})
    data["statements"][key] = {"schema_version": 1, "example": False, "id": key, "month": month,
        "prepared_at": prepared_at, "status": "proposed", "approval": None, "transactions": transactions,
        "earned_entries": earned, "credit_only": credits}


def publish(api, config, updates):
    if not api.writable or not updates:
        return False
    name, email = os.getenv("PROGRAMS_COMMIT_NAME"), os.getenv("PROGRAMS_COMMIT_EMAIL")
    require(name and email, "write mode needs PROGRAMS_COMMIT_NAME and PROGRAMS_COMMIT_EMAIL")
    prefix = f"/repos/{config['repository']}"
    repository = api.request(prefix)
    base = repository["default_branch"]
    head = api.request(f"{prefix}/git/ref/heads/{base}")["object"]["sha"]
    require(head == os.environ.get("GITHUB_SHA"), "default branch advanced; rerun before proposing updates")
    branch = "bounty-record-updates"
    pulls = list(api.pages(f"{prefix}/pulls", state="open", head=f"iceroot-network:{branch}"))
    if pulls:
        print("An update pull request is open; retaining this run as an artifact for review.")
        return False
    commit = api.request(f"{prefix}/git/commits/{head}")
    tree = api.request(f"{prefix}/git/trees", "POST", {"base_tree": commit["tree"]["sha"], "tree": [
        {"path": path, "mode": "100644", "type": "blob", "content": content} for path, content in sorted(updates.items())]})
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    identity = {"name": name, "email": email, "date": timestamp}
    created = api.request(f"{prefix}/git/commits", "POST", {"message": "Update bounty records and statements",
        "tree": tree["sha"], "parents": [head], "author": identity, "committer": identity})
    refs = api.request(f"{prefix}/git/matching-refs/heads/{branch}")
    if any(ref["ref"] == f"refs/heads/{branch}" for ref in refs):
        api.request(f"{prefix}/git/refs/heads/{branch}", "PATCH", {"sha": created["sha"], "force": True})
    else:
        api.request(f"{prefix}/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": created["sha"]})
    api.request(f"{prefix}/pulls", "POST", {"title": "Update bounty records and statements", "head": branch, "base": base,
        "body": "Review claims, ratings, eligibility, bindings and reserved budgets. New entries are proposals. Statements contain unsigned payment instructions. This workflow does not pay."})
    return True


def clear_previous_output(output, updates):
    """Remove record files an earlier run left in the output directory, so the folder matches this
    run's review. Only the bot's own record folders are touched; the removed names are reported."""
    removed = []
    for folder in ("entries", "bounties", "bindings", "statements", "genesis", "programs"):
        for path in sorted((output / folder).glob("*.json")) if (output / folder).is_dir() else []:
            name = f"{folder}/{path.name}"
            if name not in updates:
                path.unlink()
                removed.append(name)
    return removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, default=Path("bot-output"))
    parser.add_argument("--month", help="closed UTC month, YYYY-MM")
    parser.add_argument("--write", action="store_true", help="open a pull request when a write token is present")
    parser.add_argument("--notify", action="store_true", help="also synchronize public source comments and display labels")
    parser.add_argument("--offline", action="store_true", help="prepare a statement from local records only")
    args = parser.parse_args()
    try:
        data, config = validate(args.root)
        before = copy.deepcopy(data)
        token = os.getenv("PROGRAMS_BOT_TOKEN", "")
        api = GitHub(token or os.getenv("GITHUB_TOKEN", ""), writable=bool(token and args.write and not args.offline))
        schemas = {folder: load(args.root / "schemas" / f"{kind}.schema.json")
                   for folder, kind in (("entries", "entry"), ("bounties", "bounty"), ("bindings", "binding"))}
        notifications = []
        notes = [] if args.offline else scan(api, data, config, schemas, notifications)
        notifications.extend(record_notifications(before))
        if args.month:
            prepare_statement(data, config, args.month, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), notes)
        validate_data(data, config)
        updates = {}
        for folder, records in data.items():
            for key, value in records.items():
                if before[folder].get(key) != value:
                    updates[f"{folder}/{key}.json"] = json.dumps(value, indent=2) + "\n"
        args.output.mkdir(parents=True, exist_ok=True)
        removed = clear_previous_output(args.output, updates)
        (args.output / "review.json").write_text(json.dumps({"read_only": not api.writable, "notes": notes,
                                                          "updates": sorted(updates), "notifications": notifications,
                                                          "removed_previous_run_files": removed}, indent=2) + "\n")
        for path, content in updates.items():
            dest = args.output / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        opened = publish(api, config, updates)
        if args.notify:
            notify_sources(api, notifications)
        print(f"Prepared {len(updates)} record updates and {len(notes)} review notes. Pull request opened: {opened}.")
        return 0
    except (Invalid, OSError, ValueError, KeyError) as error:
        print(f"Bot stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
