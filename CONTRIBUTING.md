# Contributing

## Contributor License Agreement

Outside pull requests are welcome against `dev`. Sign the IceRoot [Contributor License Agreement](https://github.com/iceroot-network/.github/blob/prod/CLA.md) once before your first merge by following the [signing instructions](https://github.com/iceroot-network/.github/blob/prod/CONTRIBUTING.md#contributor-license-agreement). You keep your copyright. If you contribute for an employer, read section 8 of the agreement first. You cannot earn a bounty until you sign.

Issues are welcome. Please open one for a bug, a question or an idea. Private
security reports are welcome too. Send them as [SECURITY.md](SECURITY.md)
describes. Do not put exploit details in a public issue.

Everything in this repository is licensed as the [README](README.md) says.

## Changes by pull request

Propose changes by pull request. For a program or record change, include the program, evidence, amount in base units, eligibility and related-party disclosure. Do not include unpublished vulnerability details, secrets or personal information. Use [private reporting](https://github.com/iceroot-network/.github/security/advisories/new) for vulnerabilities.

Read [the program rules](README.md), [the data format](FORMAT.md) and the relevant folder README. Match each filename to its record id. Accepted bounty metadata and the entry share an id. Retain rejected and cancelled records. Do not change a settled record or silently replace a signed link. Add a new link revision and allow seven days. Correct a merged fund record or summary with [a new revision](funds/README.md#corrections).

Run these offline checks before submitting:

```sh
python3 scripts/validate.py
python3 scripts/validate.py --examples
python3 scripts/funds.py
python3 scripts/funds.py --examples
python3 -m unittest discover -s tests -v
```

For a change to existing history, also run `python3 scripts/validate.py --base <full-base-commit-hash>` and `python3 scripts/funds.py --base <full-base-commit-hash>`. CI runs these comparisons on pull requests and pushes where a prior commit exists. A fund record is final once it is merged, so a push to a working branch skips the second comparison.

Maintainers check the CLA, ratings, the first complete report, duplicates and root causes, claim authorship, team exclusion, related-party disclosures, signed links and chain evidence. They review pool and program budgets together.

To confirm a claim, [review the current text and calculate its digest](BOT.md#claim-comments). Post `/bounty approve <uid> <comment_id> <digest>` in a new comment at least one second after the last claim update. Re-approve pending claims after edits or if the earlier approval omitted the digest.

New bot records are proposals. Once the listing merges, record its approval URL and UTC merge time. Approving an entry does not sign a payment. Two pool keys must approve each payment separately in the wallet.

The [rate](BOT.md#rates-and-cap-priority) follows the earliest verified UTC arrival of the report or pull request, including the original private report for security issues. Later acceptance and claim edits leave the rate unchanged. Posted tasks keep the announced offer. In one scan, verified acceptance time determines priority under the cap, with ties broken by item URL in ascending order. Older queued rewards go first at rollover. The **Bounty records** workflow is currently disabled.

For a monthly run, review and merge the proposed statement, then record its approval and export the unsigned instructions. Check addresses, network, fees, current balance, finality and memo in the signing tool. Record the final transaction receipt afterward. Paid contributions get a `bounty: paid` label and a record link on their GitHub issue or pull request (the bot adds them with `--notify`).

The default branch requires a pull request and a passing `validate` check. The maintainer reviews the diff and merges the pull request. That merge and the passing check on the final commit record the decision. No separate approval is required. Changes to workflows, schemas, scripts, maintainer ids, pool accounts, caps and verification evidence need particular care during review.
