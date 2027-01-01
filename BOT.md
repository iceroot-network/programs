# Bounty bot operations

The Python bot reads public GitHub repositories, labels, label-event actors and claim comments. It proposes entries, bounty records, pending bindings and monthly statements. It never rates work, signs transactions, submits transfers, reads wallet keys or consumes draft advisories. Untrusted comment text is parsed as data, never evaluated as code. Only the default branch can run the scheduled write job.

## Setup

The **Bounty records** workflow is disabled. The schedule and notification steps below describe how it works when enabled. Claim and account-link comments are not collected automatically while it is disabled.

1. [config.json](config.json) lists the numeric GitHub IDs trusted to confirm claims and labels in `maintainer_ids`. The same two accounts are listed in `team_ids` and cannot earn rewards. Review changes to either list by pull request.
2. Install the labels below on the public repositories. The collector discovers public, non-archived, non-fork repositories in `iceroot-network`; `solar-core-ref` is excluded. No repository count is assumed.
3. For pull request creation, set the secret **`PROGRAMS_BOT_TOKEN`** to an organization-approved fine-grained token. Grant contents write and pull requests write on `programs`, and issues and pull requests write on source repositories for courtesy comments and display labels. Public advisory reads must also be available. The scheduled job uses `--notify` to greet first-time contributors and synchronize reviewed reward and binding notices. Omit `--notify` and grant only source read permissions to disable those source writes. The bot never changes portal pages.
4. A GitHub App installation token with equivalent permissions can replace the token. Mint a short-lived token in a trusted workflow step and pass it as `PROGRAMS_BOT_TOKEN`. The supplied workflow does not store or mint an App private key. Set repository variables `PROGRAMS_COMMIT_NAME` and `PROGRAMS_COMMIT_EMAIL` to the project's approved commit identity. Dates use UTC; commit messages have no trailers.
5. Publish real pool addresses, mainnet time and binding deadline in `config.json` when decided. Do not substitute example values. Check actual balances and fees outside this offline record before signing.

Without `PROGRAMS_BOT_TOKEN`, scheduled and manual runs use the read-only `GITHUB_TOKEN` for public reads and save downloadable artifacts. No remote write occurs, even with `--write`. Outside Actions, authenticated public reads can use `GITHUB_TOKEN`, or run without a token subject to GitHub's lower rate limit. An outage, rate limit or refused token (any API error other than "not found") stops the run with no output, instead of treating a partial scan as complete; rerun it later. A missing item (404) is a finding about that item only. No live GitHub run is needed for tests.

When enabled, the workflow runs at minute 17 hourly and at 00:37 UTC on the first of the month. Scheduled workflows use the default branch and may be delayed or disabled after inactivity. See [GitHub's scheduling documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). Manual runs accept an optional closed UTC month. Overlapping runs are serialized. An existing bot pull request is preserved for review. New changes remain in the artifact until it is resolved. The bot verifies that its checkout still matches the default branch before publishing.

## Labels

Maintainers apply exactly one rating label:

| Kind | Labels |
| --- | --- |
| Security | `bounty: critical`, `bounty: high`, `bounty: medium`, `bounty: low` |
| Ordinary bug | `bounty: confirmed bug` |
| Contribution | `bounty: tier 1`, `bounty: tier 2`, `bounty: tier 3`, `bounty: posted`, `bounty: credit`, `bounty: none` |

Also create `bounty: approved`, `bounty: duplicate`, `bounty: private report confirmed`, `bounty: awaiting binding` and `bounty: paid`. The last two are display labels, added by notifications from reviewed records. With `--notify`, settling, binding or cancelling a reward removes the older `bounty: awaiting binding` label. Cancellation leaves other labels unchanged and posts no comment. The collector checks the latest application or removal event for each trusted rating and acceptance label against the configured numeric maintainer ids. GitHub's [issue event API](https://docs.github.com/en/rest/issues/events) supplies that history. A label alone, applied by an unlisted account, cannot accept a reward.

For security, create the public tracking issue only **after** advisory publication. Match its severity label to the published advisory and add `bounty: private report confirmed` after checking that the original report was private. Private intake and the mapping from report to public claimant are reviewed by maintainers. The bot fetches only the explicitly named public advisory, from the tracking issue's repository or, failing that, from the organisation's `.github` repository, where private reports can also be filed. It checks the advisory's published state and severity and never copies its body. It cannot discover unpublished security rewards. [Repository advisory API](https://docs.github.com/en/rest/security-advisories/repository-advisories).

## Claim comments

The bot recognises claims and account links by their GitHub comment numbers even after a repository changes name. The contributor posts exactly this command followed by one JSON object, without a code fence. The command line may end in LF or CRLF:

```text
/bounty claim
{"related_party":false,"relationship":null,"team_member":false,"advisory":null}
```

Related claimants set `related_party` to `true` and describe the relationship. A published security claim puts its `GHSA-...` id in `advisory`. Do not paste an address into a claim.

A listed maintainer reviews the current claim and posts a new comment on the same issue or pull request.

```text
/bounty approve <uid> <comment_id> <digest>
```

The approval's `created_at` must be strictly later than the claim's `updated_at`. Same-second approvals and old approvals without a digest no longer count. **Re-approve pending claims** in either case and after any later claim edit. Post a fresh comment because editing an approval leaves its creation time unchanged.

`uid` is the claimant's numeric GitHub user ID and `comment_id` is the claim comment's numeric ID. To calculate `digest`, start with the current GitHub comment body, including `/bounty claim`. Apply Python's `str.strip()` to remove only outer whitespace, encode as UTF-8 and take the first 16 lowercase hex characters of SHA-256. Keep all internal whitespace, line endings and JSON formatting. The example claim gives `bf0eb7cff980e619` with LF and `538c6487be9295da` with CRLF.

To preview the text and matching command together, replace `REPO` and `COMMENT_ID` and run this from the repository root. Review the displayed text before posting the command.

```sh
gh api repos/iceroot-network/REPO/issues/comments/COMMENT_ID | PYTHONPATH=scripts python3 -c '
import json, sys
from bot import approval_command
claim = json.load(sys.stdin)
print(repr(claim["body"]))
print(approval_command(claim))'
```

The approval must be created after the claim's last edit. There must be exactly one approved current claim. For ordinary bugs and contributions, the claim author must also be the issue or pull request author. For public security tracking, the maintainer explicitly confirms the original private reporter. Add the trusted acceptance and rating labels. Contributions must be merged pull requests, except posted tasks and credit-only records; ordinary bugs and posted issue tasks must be closed. Acceptance and reproduction evidence still need human review.

For a posted task, a listed maintainer writes an unedited `/bounty offer <whole ROOT amount>` comment before the claim. Reviewers must also establish that the offer preceded work, since a claim timestamp alone cannot prove when work started. The amount cannot exceed 12,500 ROOT. To record a duplicate, use `bounty: duplicate` and one maintainer comment `/bounty duplicate <public original URL>`. The duplicate reserves an id but earns no entitlement. Related symptoms and split pull requests must be linked during review; the bot cannot infer a shared root cause.

From the same GitHub account, [sign with your existing testnet account and post the link](bindings/README.md) in a separate, unedited comment on that item. A successful scan of a new claim proposes the reward and records a valid link as `pending`. A later scan of a recorded source can add a new link. Link history follows GitHub publication time across issues. Reviewers check conflicting posts separately.

If the proposal is missing, check the rating and acceptance labels, both IDs and the digest in the approval, and the comment timestamps. Check that the link comment was never edited. A maintainer can check the scan's `review.json` and the approver's numeric GitHub ID in [config.json](config.json). Claim approval, merged listing approval and signature verification are separate steps.

Reviewers must confirm the claimant has [signed the CLA](https://github.com/iceroot-network/.github/blob/prod/CONTRIBUTING.md#contributor-license-agreement) before approving a reward. The collector checks team exclusion at proposal time. Reviewers check again at approval. Joining the team later does not invalidate an approved or settled reward.

## Rates and cap priority

- **Arrival sets the rate.** The collector stores the earliest verified submission time in UTC as `rate_basis_at`. It uses the issue or pull request's GitHub `created_at`. For a private report it uses the published advisory's `created_at`. Before confirming private intake, verify that this matches the original report. If it differs or is unavailable, review the original submission time and amount manually before listing. Never use the public tracking issue or publication date as a substitute.
- **The table applies from its UTC start time.** Append quarterly tables to `RATE_SCHEDULE` in `scripts/validate.py`. Closing, merging, publishing, claiming or editing a claim cannot reprice a report or pull request. Posted tasks use the original offer. Existing sources retain their records on later scans.
- **Verified acceptance sets cap priority.** The later of the last claim update and the applicable merge, closure or advisory publication sets `recorded_at`, the entry's `earned_at` and its initial budget period. Across all repositories in a scan, each pool reserves its cap in order of verified acceptance time, with ties broken by item URL in ascending order. Older queued rewards retain priority at rollover.

## Review and payment

Bot output under `bot-output/` includes proposed JSON files and `review.json` with items that need attention. Every run first removes record files an earlier run left in the output folder and lists them as `removed_previous_run_files`, so reusing a folder never leaves obsolete proposals beside a clean review. A malformed claim or link post by another participant is reported as its own note and never blocks an approved claim on the same item. It flags merged pull requests from outside the team that have no bounty label, and rejected or incomplete claims. New entries start as `proposed`, or `queued` if the shared yearly cap is exhausted. The bot does not merge its own pull request or promote a proposal to approval. A reviewer records the merged listing URL and time, then sets `earned`, `bound` or `approved` as appropriate. Reviewed bindings are attached by updating the entry's payment details, fingerprint and memo together.

The bot records the statement time before it reads comments. Each close checks all unlisted approved earnings and accepted credits through that month. Approval can delay recognition. Retrying a closed month reports missing IDs in `review.json` without editing the statement. Review those IDs at the next close. A paid entry can still need recognition and never gets a second transfer. Cancelled entries are not earnings. For the previous month, the bot includes approved unpaid entries and eligible carryovers, oldest first. Before mainnet, statements record earnings and credit-only items without transfer instructions. After mainnet, approved unpaid entries with an eligible reservation and any required binding enter transactions. Carryovers retain their original budget period, including when an anniversary falls inside the month. If another budget year starts after statement approval, [review outstanding instructions](statements/README.md) before a fresh export. Keep the original approval with any paid rows and seek fresh approval for the remaining rows in a later statement. Items already in a statement or genesis manifest are excluded. Promote queued items through review, oldest first, before newer work in the next period. An existing statement is preserved instead of being overwritten.

```sh
python3 scripts/bot.py --offline --month 2026-08 --output bot-output
python3 scripts/bot.py --month 2026-08 --output bot-output
python3 scripts/bot.py --write --month 2026-08 --output bot-output
```

After the monthly statement merges, record its approval evidence and set its status to `approved`. Export it for the signers:

```sh
python3 scripts/prepare.py --statement MONTH-2030-03 --output payment-output/transfers.json
```

That command is illustrative and refuses absent or unapproved records. If some transfers were already paid and recorded, run it again: it exports only the entries still approved and unpaid, and says how many settled ones it skipped. The output is a set of **unsigned transfer instructions**, one per entry with its exact memo. It is not serialized chain transaction bytes and has no invented nonce, fee or network hash. Wallet import support for this format still needs integration. Signers must construct or import the transfers with the current wallet, check every field and use two of the pool's three keys. There is no additional payment waiting period.

After finality, reviewers add the actual receipt to each entry, set entry and bounty status to `paid`, and update the statement. The indexer endpoint and finalized transaction response contract are not published here, so the bot does not claim to verify or mark payments automatically. With `--notify`, it reflects the merged receipt records in source comments and the `bounty: paid` label. Notification markers make reruns idempotent.

To prepare a draft program-reward genesis manifest from reviewed bound entries:

```sh
python3 scripts/prepare.py --genesis GENESIS-MAINNET --cutoff <published-UTC-cutoff> --output payment-output/genesis.json
```

The draft lists eligible credits. Review the command output for deferred approvals and each excluded binding with its reason. Verification at the cutoff qualifies, while verification even one second later does not. Previewing the draft leaves entries bound and does not freeze the manifest. The cutoff is not decided here. Frozen manifests require published mainnet and binding dates. This manifest is input for review and the genesis builder, not a command that launches a chain.

## Binding verification boundary

The collector never automatically marks a signature valid. A reviewer must verify the exact signed message, public key and derived address with a conforming SDK (the Go SDK's `VerifyMessage`; [bindings/README.md](bindings/README.md#verifying-a-link) has a ready check program), check the GitHub author, then record verification evidence. Mainnet binding evidence must show the finalized transaction, its linked sender, exact memo, order and timestamp. Record a replacement binding transaction only after reviewing the latest valid transaction before the deadline. The offline validator enforces the recorded seven-day rule and payment consistency; it does not substitute for these cryptographic checks.

Automated signature verification, chain receipt ingestion and wallet import remain integration work. Pending bindings cannot produce payments. This keeps collection and review usable while those interfaces are completed.
