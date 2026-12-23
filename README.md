<p align="center">
  <img src="banner.png" alt="IceRoot Programs — Public programs, bounties, and payout records" width="100%" />
</p>

<div align="center">

# IceRoot Programs

**Public program directory, security & contribution bounty record, account bindings, and monthly payout statements for [IceRoot](https://iceroot.com)** — a post-quantum Layer 1 blockchain for digital asset continuity (`ML-DSA-65` / FIPS 204, `QDPoS`, `Seedbed` native assets).

<p>
  <a href="https://github.com/iceroot-network/programs/actions/workflows/validate.yml"><img src="https://github.com/iceroot-network/programs/actions/workflows/validate.yml/badge.svg" alt="Validate Records" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0_%2B_CC--BY--4.0-0e202c?style=flat&labelColor=07121b&color=52c9e4" alt="Apache-2.0 and CC-BY-4.0 License" /></a>
  <a href="https://docs.iceroot.com/core/cryptography/"><img src="https://img.shields.io/badge/Post--Quantum-ML--DSA--65-0e202c?style=flat&labelColor=07121b&color=52c9e4" alt="Post-Quantum ML-DSA-65" /></a>
  <a href="https://docs.iceroot.com/network/status/"><img src="https://img.shields.io/badge/Status-Pre--Mainnet_Record-0e202c?style=flat&labelColor=07121b&color=8adff2" alt="Pre-Mainnet Record" /></a>
</p>

[Website](https://iceroot.com) · [Docs](https://docs.iceroot.com) · [Explorer](https://scan.iceroot.com) · [Downloads](https://iceroot.com/downloads) · [Whitepaper](https://docs.iceroot.com/reference/whitepaper/) · [Community Programs](https://iceroot.com/community-programs) · [Security Policy](SECURITY.md)

</div>

---

> [!NOTE]
> **Pre-mainnet status and funding:** There is no ICO, presale or private sale, and no genesis ROOT is reserved for founders, shareholders or the team. Genesis allocations are not sold to fund Mono Labs; ROOT that the Development and Ecosystem Funds earn from block rewards may be sold to pay for their documented purposes. The pools pay in ROOT and do not sell it. Not selling genesis ROOT to finance Mono Labs is a commitment. Neither these records nor the chain can prove it, because a transfer on the chain does not show whether ROOT was sold elsewhere. Pool and fund addresses are not published yet, and the target date of mainnet can still change; `null` values in [config.json](config.json) and [funds/funds.json](funds/funds.json) mean unknown, not an address or launch announcement. The protocol does not enforce program or fund spending rules. The [documentation site](https://docs.iceroot.com/programs/) describes this repository. The [explorer](https://scan.iceroot.com) shows a payout's memo, with the entry id and fingerprint, as plain text; linking it to the entry here is planned and not built yet, so look the id up in [entries/](entries/README.md) by hand.

> [!IMPORTANT]
> **Found a security vulnerability?** [Report privately via GitHub Security Advisories](https://github.com/iceroot-network/.github/security/advisories/new) first. Private disclosure is required for security bounty eligibility — do not open public issues, claims, or payout records until the advisory is published.

---

## Covered Program Pools

Entries record what each ROOT payout is for. Maintainers review entries; each covered pool's **2-of-3 multisig** approves and signs its payments. Automation proposes updates and prepares unsigned payment instructions only — it never holds keys or executes payments.

Mainnet genesis is planned with **six pool accounts**, and all six follow this list. The allocations are provisional until the mainnet genesis is sealed.

| Pool | Genesis Allocation (ROOT) | Tracking Scope |
| --- | ---: | --- |
| **Security and bug bounties pool** | `30,000,000` | `SEC` security reports and `BUG` confirmed bugs |
| **Developer ecosystem pool** | `20,000,000` | `DEV` accepted code, tests, documentation, and posted bounties |
| **Testnet and launch participation pool** | `20,000,000` | Testnet and launch participation. Founders and the team cannot take a share of it. The earning rules are not published yet |
| **Ecosystem campaigns pool** | `10,000,000` | Approved ecosystem campaign programs. The detailed rules are not published yet |
| **Long-term reserve pool** | `10,000,000` | Later programs. A program must be on this list before the pool pays for it. The detailed rules are not published yet |
| **Community and ambassadors pool** | `10,000,000` | Community and ambassador programs. The plan is to pay the [community rewards](https://iceroot.com/community-rewards) from this pool. The detailed rules are not published yet |

The six allocations add up to the genesis supply of `100,000,000` ROOT. No genesis allocation is reserved for founders, shareholders or team members.

Participation shares that are earned and bound before mainnet are credited to the participants at genesis. The rest of that pool stays in its own account and pays launch participation later. No program draws on it yet, and this repository holds no participation records.

The Development Fund and the Ecosystem Fund are separate from the genesis pools. Each starts at zero and receives 5% of every block reward. The records of what they do with it live in [funds/](funds/README.md). Format available; records start after mainnet genesis.

---

## Security & Contribution Bounties

Security reports and confirmed bugs draw from the **Security and bug bounties pool**; accepted code, documentation, and tests draw from the **Developer ecosystem pool**. Maintainers determine severity, tier, acceptance, and duplicates.

The schedule below is **provisional** in ROOT. Maintainers review it quarterly. The final table is not published yet. A review never reduces an earned reward. The rate is the one in effect when your report or pull request first arrives, using the earliest verified submission time in UTC. For security reports, that means the original private submission. A later close, merge, advisory publication, claim or claim edit cannot raise or lower that rate. Posted tasks keep their announced offer.

### Security & Bug Rewards (`SEC` / `BUG`)

| Severity / Category | Provisional Reward (ROOT) | Qualifying Scope |
| --- | ---: | --- |
| 🔴 **Security: Critical** | `50,000` | Theft, creation or permanent freezing of assets, signature bypass, conflicting finality within the stated fault bounds, remote code execution or key theft |
| 🟠 **Security: High** | `12,500` | Network-wide loss of production or finality within the fault bounds, temporary chain split, disagreement on block validity or signing something other than the approved action |
| 🟡 **Security: Medium** | `2,500` | Remote crash of one node or indexer, disproportionate resource exhaustion, or disclosure of private data other than keys |
| 🔵 **Security: Low** | `500` | Limited but demonstrated security effects |
| 🟢 **Confirmed bug** | `250` | Confirmed reproducible bug with no security effect |
| **Yearly cap (`SEC` + `BUG` shared)** | `750,000` | One shared pre-mainnet cap; yearly periods start at mainnet genesis |

### Developer Contribution Rewards (`DEV`)

| Tier / Category | Provisional Reward (ROOT) | Qualifying Scope |
| --- | ---: | --- |
| ⭐ **Contribution: Tier 1** | `2,500` | Major features, subsystems, tools, test suites, and substantial refactoring |
| ⭐ **Contribution: Tier 2** | `1,000` | Tested fixes, measured performance improvements, and new guides |
| ⭐ **Contribution: Tier 3** | `250` | Smaller tested fixes, additional tests, and substantive documentation corrections |
| 📌 **Posted bounty** | `Up to 12,500` | Scoped tasks whose ROOT amount is stated before work starts |
| **Yearly cap (`DEV`)** | `375,000` | One pre-mainnet cap; yearly periods start at mainnet genesis |

Typos, link fixes, formatting, routine dependency updates, and generated files receive credit only. There are no rankings or monthly bonuses. External audits, security research, and grants use separate programs and budgets.

**Cap priority.** Within each pool, new proposals in the same scan take the remaining cap in order of verified acceptance time, with ties broken by item URL in ascending order. The collector uses the later of the last claim update and the applicable merge, closure or advisory publication for this time and the budget period.

Rewards that exceed the remaining cap queue in full for the next period. They count against the total program and pool allocations. Reviewers carry older queued rewards forward first, ahead of newer work in the same pool. New rewards in paused or closed programs also queue for review without reserving yearly capacity.

---

## How to Participate

Outside pull requests are welcome against `dev`. Sign the [Contributor License Agreement](https://github.com/iceroot-network/.github/blob/prod/CLA.md) once before your first merge using the [signing instructions](https://github.com/iceroot-network/.github/blob/prod/CONTRIBUTING.md#contributor-license-agreement). You can submit a report before signing, but you cannot earn a bounty until you sign. If you only report and have no pull request, [sign on this page](https://github.com/iceroot-network/programs/issues/51) with one comment.

The **Bounty records** workflow is currently disabled. Claims and account links are not collected automatically.

1. **Report or contribute** — Report security vulnerabilities privately via [GitHub Security Advisories](https://github.com/iceroot-network/.github/security/advisories/new). Submit ordinary bugs as public issues. Send code, tests and documentation by pull request. See the [bounty rules](https://github.com/iceroot-network/.github/blob/prod/CONTRIBUTING.md#bounties).
2. **Claim after acceptance** — Provide a working reproduction or complete the contribution. Once accepted, post the [claim comment](BOT.md#claim-comments) from your GitHub account disclosing any team or related-party relationship. A maintainer confirms the text with `/bounty approve <uid> <comment_id> <digest>`. Ask for fresh approval if you edit the claim or the earlier approval omitted the digest. Earnings bind to your immutable numeric GitHub account ID.
3. **Link your testnet account** — Post a [signed account link](bindings/README.md). New or changed GitHub-to-testnet links take effect after **7 days** (keep historical link records). Maintainers verify the post author, exact message, signature, and derived account.
4. **Bind your mainnet address** — From the linked testnet account, send a participation binding transaction with memo `iceroot:bind:v1 <mainnet address>` before the announced deadline (not published yet; testnet balances never carry over).
5. **Receive genesis or monthly payout** — Eligible pre-mainnet rewards with a published advisory (where applicable) and verified binding become liquid mainnet genesis allocations from block 1. Unpublished security reports at the genesis cutoff are listed after publication and paid in a monthly post-mainnet run. Treatment of bounty rewards still unbound at the deadline is **not decided yet**.

After mainnet, approved rewards are paid manually once per month from each pool's 2-of-3 multisig (one transaction per entry with its memo). Post-mainnet account-linking rules for new earners are not published yet; pasted payout addresses are never accepted as proof.

---

## Repository Layout

| Directory | Contents |
| --- | --- |
| [programs/](programs/README.md) | One definition per program (initially `SEC`, `BUG`, and `DEV`) |
| [entries/](entries/README.md) | One payment entitlement per stable entry ID |
| [bounties/](bounties/README.md) | Review and claim records sharing the entry ID for accepted rewards |
| [bindings/](bindings/README.md) | Signed GitHub-to-testnet account links and mainnet binding evidence |
| [statements/](statements/README.md) | Monthly statements containing separate unsigned transfer instructions |
| [genesis/](genesis/README.md) | Manifests of program rewards allocated at mainnet genesis |
| [funds/](funds/README.md) | Transfers, conversions, expenditures and summaries by quarter of the Development Fund and the Ecosystem Fund |
| [schemas/](schemas/README.md) | Offline JSON Schemas validated without network access |
| [scripts/](scripts) | Offline validators, record bot, and payment preparation tooling |
| [tests/](tests) | Offline unit tests and isolated example fixtures |

---

## Detailed Rules & Local Tooling

<details>
<summary><strong>Scope, eligibility, duplicates & related-party disclosure</strong></summary>

- **In scope:** Public `iceroot-network` repositories delivering IceRoot software, tools, or documentation join once public (default branch and latest release). `solar-core-ref` is excluded unless the same flaw affects IceRoot. Third-party dependency bugs qualify only when exploitable through IceRoot's usage (report upstream first).
- **Out of scope:** Third-party forks, limits documented in the whitepaper, scanner output without a reproduction, social engineering, physical attacks, volumetric DoS, and attacks requiring a stolen key, compromised machine, or malicious browser extension.
- **Eligibility.** You need a GitHub account and a signed CLA. People paid for IceRoot work, pool or fund key holders and bounty raters cannot earn bounties. Work already paid for under contract is ineligible. Validators and related parties earn at standard rates. People or projects related to the IceRoot team, including Monolythium and LYTH, must disclose the relationship for the `related-party` record. Holding LYTH or running an independent validator alone does not make someone a related party.
- **Duplicates & reviews:** Only the first complete, reproducible report of a root cause earns a reward (reporting a flaw and writing its fix counts as one root cause; split PRs count as one contribution). Repeated reports without a working reproduction may lead to exclusion. Maintainers explain ratings and allow one second-review request. A bounty is counted per eligible contribution, with its own entry id, not per person: one contributor can be rewarded for several distinct contributions to the same program, and duplicates of one root cause earn once. Paid contributions carry a `bounty: paid` label on their GitHub issue or pull request, with a comment linking to the record.
- **One reward per root cause:** symptoms of one underlying fault are one report, whether they are filed together or split across issues, advisories or severities. Lists of small documentation corrections count as one contribution per document pass, not per line. A later report of the same root cause, including one by the same reporter at a different severity, is recorded as a duplicate.
- **Severity must be argued:** state which row of the reward table your report meets and why, including what an attacker needs and what the effect is in a default deployment. Maintainers rate by demonstrated impact, not by the proposed severity or CVSS score.
- **Bugs need a reproduction:** a confirmed-bug reward needs steps that show the fault on a released build, a local devnet or a test against the current `dev` branch. Reports based on reading code alone are welcome, but they earn a reward only once the fault is reproduced, by you or by the maintainers.

</details>

<details>
<summary><strong>Proposals, approval process & payout memo format</strong></summary>

- Anyone may propose a program or entry via pull request. Maintainers review scope, evidence, amount, eligibility, related-party disclosure, and available budget; a team member merges the listing and records approval evidence (merged PR and UTC merge time) in a follow-up record update. Bot proposals are never approvals.
- An entry must be listed and approved before payment, and payment details must match. **There is no waiting period before payment** (the seven-day account-link rule is separate).
- Payment preparation rejects missing pool addresses, unverified bindings, over-budget rewards, duplicate payouts, and mismatched memos. Signers also verify real chain balance, fees, and finality, then record transaction ID, height, timestamp, and memo after finality. Entry IDs are never deleted or reused, including cancelled entries.
- Every payout memo uses `iceroot:pay:v1 <entry id> <64-character fingerprint>` as defined in [FORMAT.md](FORMAT.md). No signing keys live in this repository.
- Worked examples under each directory's `examples/` folder are marked `"example": true` with fictional addresses, signatures, dates, and evidence, and never enter live accounting, bot pull requests, or payment exports. The three live program definitions authorize no individual reward by themselves.

</details>

<details>
<summary><strong>Local validation, offline test suite & bot automation</strong></summary>

Requires **Python 3.11 or later** with zero external packages, network access, or wallet keys:

```sh
python3 scripts/validate.py
python3 scripts/validate.py --examples
python3 scripts/funds.py
python3 scripts/funds.py --examples
python3 -m unittest discover -s tests -v
python3 scripts/bot.py --offline --month 2026-08 --output bot-output
```

Pull requests and pushes run record validation and tests via [validate.yml](.github/workflows/validate.yml). The separate [Bounty records workflow](.github/workflows/bounty-bot.yml) is disabled. See [BOT.md](BOT.md) for the collector's schedule, labels, commands, permissions and review steps.

</details>

---

## IceRoot Ecosystem

| Repository | Description |
| --- | --- |
| [heartwood-core](https://github.com/iceroot-network/heartwood-core) | Rust node implementation for IceRoot |
| [desktop-wallet](https://github.com/iceroot-network/desktop-wallet) | Non-custodial post-quantum desktop wallet with native Rust ML-DSA-65 signing |
| [sdk-rust](https://github.com/iceroot-network/sdk-rust) | Rust SDK core: ML-DSA-65 keys, Bech32m addresses, transactions, keystores, and API client |
| [sdk-typescript](https://github.com/iceroot-network/sdk-typescript) | TypeScript / JavaScript WebAssembly SDK for browsers, Node, and Tauri |
| [sdk-go](https://github.com/iceroot-network/sdk-go) | Pure-Go SDK with embedded WebAssembly core |
| [programs](https://github.com/iceroot-network/programs) | Public community programs, security bounty record, monthly statements, and payout bindings (this repository) |

---

## Security, Contributing & License

- **Documentation:** [Program list](https://docs.iceroot.com/programs/) · [Bounty program](https://docs.iceroot.com/programs/bounties/) · [ROOT supply & distribution](https://docs.iceroot.com/network/root/) · [Record format](FORMAT.md) · [Automation](BOT.md)
- **Security:** See [SECURITY.md](SECURITY.md) for private vulnerability reporting and disclosure timelines.
- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [FORMAT.md](FORMAT.md).
- **License:** see the [License](#license) section below. See also [NOTICE](NOTICE).

## License

The scripts are licensed under the [Apache License, Version 2.0](LICENSE)
(Apache-2.0). The program records and documents are licensed under
[Creative Commons Attribution 4.0 International](LICENSES/CC-BY-4.0.txt)
(CC-BY-4.0). [REUSE.toml](REUSE.toml) lists every path.

The IceRoot name and logos are all rights reserved. See
[TRADEMARK.md](TRADEMARK.md). Copyright notices are in
[COPYRIGHT.md](COPYRIGHT.md).

The scripts were already Apache-2.0 in earlier releases. From this version on,
the program records and documents are stated to be CC-BY-4.0, and the IceRoot
name and logos are stated to be all rights reserved.
