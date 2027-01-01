# Contributing to IceRoot Programs

First read the [general IceRoot rules](https://github.com/iceroot-network/.github/blob/prod/CONTRIBUTING.md): issues, titles, tests, review. This file adds the commands
of this repository. Open your pull request against `dev`.

**Security fault? Do not open an issue or a pull request.** See
[SECURITY.md](SECURITY.md).

## Set up

Python 3. The checks need no network.

## Format and lint

This repository has no formatter or linter today. Keep the style of the file you change.

## Before you open a pull request

```sh
python3 scripts/validate.py &&
python3 scripts/validate.py --examples &&
python3 scripts/funds.py &&
python3 scripts/funds.py --examples &&
python3 -m unittest discover -s tests -v
```

For a change to existing history, also run:

```sh
python3 scripts/validate.py --base <full-base-commit-hash>
python3 scripts/funds.py --base <full-base-commit-hash>
```

## Program and record changes

Include the program, the evidence, the amount in base units, eligibility and related-party disclosure.
Do not include unpublished vulnerability details, secrets or personal information. Use
[private reporting](https://github.com/iceroot-network/.github/security/advisories/new) for
vulnerabilities.

Read [the program rules](README.md), [the data format](FORMAT.md) and the folder README. Match each file
name to its record id. Accepted bounty metadata and the entry share an id. Keep rejected and cancelled
records. Do not change a settled record or silently replace a signed link: add a new link revision and
allow seven days. Correct a merged fund record with [a new revision](funds/README.md#corrections).

## For maintainers

Check the CLA, ratings, the first complete report, duplicates and root causes, claim authorship, team
exclusion, related-party disclosures, signed links and chain evidence. Review pool and program budgets
together. Take particular care with workflows, schemas, scripts, maintainer ids, pool accounts, caps and
verification evidence.

To confirm a claim, [review the current text and calculate its digest](BOT.md#claim-comments). Post
`/bounty approve <uid> <comment_id> <digest>` in a new comment at least one second after the last claim
update. Approve pending claims again after edits, or if the earlier approval had no digest.

New bot records are proposals. When the listing merges, record its approval URL and UTC merge time.
Approving an entry does not sign a payment. Two pool keys must approve each payment separately in the
wallet.

The [rate](BOT.md#rates-and-cap-priority) follows the earliest verified UTC arrival of the report or pull
request, including the original private report for security issues. Later acceptance and claim edits do
not change it. Posted tasks keep the announced offer. In one scan, verified acceptance time decides
priority under the cap, ties by item URL in ascending order. Older queued rewards go first at rollover.
The **Bounty records** workflow is currently disabled.

For a monthly run, review and merge the proposed statement, then record its approval and export the
unsigned instructions. Check addresses, network, fees, current balance, finality and memo in the signing
tool. Record the final transaction receipt afterwards. Paid contributions get a `bounty: paid` label and
a record link (the bot adds them with `--notify`).

A pull request needs a passing `validate` check and two maintainer approvals on the newest commit.

## Contributor License Agreement

Sign the IceRoot [Contributor License Agreement](https://github.com/iceroot-network/.github/blob/prod/CLA.md) once, on your first pull request, by commenting with the sentence the CLA check asks for. You keep your copyright. If you contribute for an employer, a client or a school, read
[this section of the general rules](https://github.com/iceroot-network/.github/blob/prod/CONTRIBUTING.md#contributor-license-agreement)
**before** you open the pull request.

You cannot earn a bounty until you sign.

Everything in this repository is licensed as the [README](README.md) says.
