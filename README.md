# IceRoot Programs

Public program directory, security and contribution bounty record, account bindings, and monthly payout statements for **IceRoot**, a post-quantum Layer 1 blockchain for digital asset continuity (ML-DSA-65 / FIPS 204, QDPoS, Seedbed native assets).

Entries record what each ROOT payout is for. Maintainers review entries; each covered pool's 2-of-3 multisig approves and signs its payments. Automation proposes updates and prepares unsigned payment instructions only; it never holds keys or executes payments.

[Website](https://iceroot.com) · [Docs](https://docs.iceroot.com) · [Explorer](https://scan.iceroot.com) · [Downloads](https://iceroot.com/downloads) · [Whitepaper](https://docs.iceroot.com/reference/whitepaper/) · [Support](https://iceroot.com/support)

**Guides:** [Program list docs](https://docs.iceroot.com/programs/) · [Bounty program docs](https://docs.iceroot.com/programs/bounties/) · [ROOT supply & distribution](https://docs.iceroot.com/network/root/) · [Record format](FORMAT.md) · [Bot & automation](BOT.md)

> **Status & commitment:** IceRoot has held no token sale and has sold no ROOT (a commitment, not something these records or the chain can prove). Pool addresses and mainnet dates are not published yet; `null` values in [config.json](config.json) mean unknown, not an address or launch announcement. The protocol does not enforce program spending rules. Both the documentation site and the explorer read directly from this repository.

---

## Covered Program Pools

Only these five genesis pool accounts are tracked by this list:

| Pool | Genesis Allocation (ROOT) |
| --- | ---: |
| Security and bug bounty pool | 30,000,000 |
| Developer ecosystem pool | 15,000,000 |
| Ecosystem campaigns pool | 10,000,000 |
| Long-term reserve pool | At least 10,000,000 |
| Community and ambassadors pool | 5,000,000 |

The team account and the Development and Ecosystem funds show balances and transfers on the explorer without program entries. The 10,000,000 ROOT testnet and launch participation pool has no pool account: earned shares are direct mainnet genesis allocations, and unearned or unbound shares move to the Long-term reserve. How that pool is split is not decided yet, and this repository holds no participation records.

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
| [schemas/](schemas/README.md) | Offline JSON Schemas validated without network access |
| [scripts/](scripts) | Offline validator, record bot, and payment preparation tooling |
| [tests/](tests) | Offline test suite and isolated example fixtures |

Each data directory contains worked examples under `examples/` marked `"example": true` with fictional addresses, signatures, dates, and evidence. Examples never enter live accounting, bot pull requests, or payment exports. The three live program definitions do not authorize any individual reward by themselves.

---

## Bounty Program

Security reports and confirmed bugs draw from the **Security and bug bounty pool**; accepted code, documentation, and tests draw from the **Developer ecosystem pool**. Maintainers determine severity, tier, acceptance, and duplicates (the bot never decides any of them).

The table below is **provisional** in ROOT and will be finalized once ROOT has an on-chain value. It is reviewed quarterly; reviews never reduce an earned reward, and the table active when a report or contribution arrives applies.

| Category | Provisional Reward (ROOT) |
| --- | ---: |
| Security: Critical | 50,000 |
| Security: High | 12,500 |
| Security: Medium | 2,500 |
| Security: Low | 500 |
| Confirmed bug (no security effect) | 250 |
| Contribution: Tier 1 | 2,500 |
| Contribution: Tier 2 | 1,000 |
| Contribution: Tier 3 | 250 |
| Posted bounty | Up to 12,500 |
| Yearly security & bug bounty cap (`SEC` + `BUG` shared) | 750,000 |
| Yearly contribution bounty cap (`DEV`) | 375,000 |

- **Security severities:** *Critical* covers unauthorized asset creation, theft, signature bypasses, or conflicting finalized blocks within stated fault bounds. *High* covers network-wide halts, determinism failures, or signing something the user did not approve. *Medium* covers inexpensive remote single-node crashes or non-key private data disclosure. *Low* covers limited but demonstrated security effects.
- **Contribution tiers:** *Tier 1* covers major features, subsystems, tools, test suites, and substantial refactoring. *Tier 2* covers tested fixes, measured performance gains, and new guides. *Tier 3* covers smaller tested fixes, additional tests, and substantive documentation corrections. Typos, link fixes, formatting, routine dependency updates, and generated files receive credit only. Posted tasks state their amount before work starts; there are no rankings or monthly bonuses.
- **Caps & queueing:** The pre-mainnet period shares one cap; after mainnet, yearly periods run from genesis and its anniversaries. Rewards above a period's remaining cap queue at full amount for the next period ahead of newer rewards and still count against total program and pool budgets. External audits, security research, and grants use separate programs and budgets.

### Scope & Eligibility

- **In scope:** Public `iceroot-network` repositories delivering IceRoot software, tools, or documentation join once public (default branch and latest release). `solar-core-ref` is excluded unless the same flaw affects IceRoot. Third-party dependency bugs qualify only when exploitable through IceRoot's usage (report upstream first).
- **Out of scope:** Third-party forks, limits documented in the whitepaper, scanner output without a reproduction, social engineering, physical attacks, volumetric DoS, and attacks requiring a stolen key, compromised machine, or malicious browser extension.
- **Who may earn:** Anyone with a GitHub account except the team (people paid for IceRoot work, pool/fund key holders, bounty raters, and contracted work already compensated under contract). Validators and related parties (people or projects related to the IceRoot team, including Monolythium and LYTH) earn at standard rates; related-party claims must disclose the relationship and are labeled `related-party` in the record (holding LYTH or running an independent validator alone does not make someone a related party).
- **Duplicates & reviews:** Only the first complete, reproducible report of a root cause earns a reward (reporting a flaw and submitting its fix counts as one root cause; split PRs count as one contribution). Maintainers explain ratings and allow one second-review request. Paid contributions carry a `bounty paid` tag on the validator portal linking back here.

### Report, Claim & Bind Workflow

1. **Report:** Report security issues privately via [GitHub Security Advisories](https://github.com/iceroot-network/.github/security/advisories/new) first (do not post public claims, records, or payouts until the advisory is published). Ordinary bugs use public issues; contributions use pull requests.
2. **Claim:** Provide a working reproduction or complete the contribution. After acceptance, post the [claim comment](BOT.md#claim-comments) from your GitHub account disclosing any team or related-party relationship. Earnings bind to your immutable numeric GitHub account ID.
3. **Link account:** Post a [signed account link](bindings/README.md). New or changed GitHub-to-testnet links take effect after seven days; keep historical link records. Maintainers verify the author, exact message, signature, and derived account.
4. **Bind mainnet address:** From the linked testnet account, send a participation binding transaction with memo `iceroot:bind:v1 <mainnet address>` before the announced deadline (not published yet; testnet balances never carry over).
5. **Payout / genesis:** Eligible pre-mainnet rewards with a published advisory (where applicable) and verified binding become liquid mainnet genesis allocations from block 1. Unpublished security reports at the genesis cutoff are listed after publication and paid in a monthly post-mainnet run. Treatment of bounty rewards still unbound at the deadline is **not decided yet** (do not assume the participation pool's rule applies).

After mainnet, approved rewards are paid manually once per month from each pool's 2-of-3 multisig (one transaction per entry with its memo). Post-mainnet account-linking rules for new earners are not published yet; pasted payout addresses are never accepted as proof.

### Proposals, Approval & Payout Memos

Anyone may propose a program or entry via pull request. Maintainers verify scope, evidence, amount, eligibility, related-party disclosure, and remaining budget; a team member merges the listing and records approval evidence (merged PR + UTC merge time) in a follow-up update. Bot proposals are never approvals.

Approved entries have **no waiting period before payment** (separate from the seven-day account-link rule). Payment preparation rejects missing pool addresses, unverified bindings, over-budget rewards, duplicate payouts, and mismatched memos. Signers verify real chain balance, fees, and finality, then record transaction ID, height, timestamp, and memo after finality. Entry IDs are never deleted or reused, including cancelled entries.

Every payment memo follows `iceroot:pay:v1 <entry id> <64-character fingerprint>` as specified in [FORMAT.md](FORMAT.md). No signing keys live in this repository.

---

## Local Validation & Tests

Requires **Python 3.11 or later** with zero external packages, network access, or wallet keys:

```sh
python3 scripts/validate.py
python3 scripts/validate.py --examples
python3 -m unittest discover -s tests -v
python3 scripts/bot.py --offline --month 2026-08 --output bot-output
```

Pull requests and pushes execute these checks automatically. Hourly and manual bot runs inspect public GitHub activity; monthly runs prepare statements (writing downloadable review artifacts when `PROGRAMS_BOT_TOKEN` is unset, or proposing pull requests when configured). See [BOT.md](BOT.md) for labels, commands, permissions, and integrations.

---

## IceRoot Ecosystem

| Repository | Description |
| --- | --- |
| [heartwood-core](https://github.com/iceroot-network/heartwood-core) | Rust node implementation for IceRoot |
| [desktop-wallet](https://github.com/iceroot-network/desktop-wallet) | Non-custodial post-quantum desktop wallet with native Rust ML-DSA-65 signing |
| [sdk-rust](https://github.com/iceroot-network/sdk-rust) | Rust SDK core: ML-DSA-65 keys, Bech32m addresses, transactions, keystores, and API client |
| [sdk-typescript](https://github.com/iceroot-network/sdk-typescript) | TypeScript / JavaScript WebAssembly SDK for browsers, Node, and Tauri |
| [sdk-go](https://github.com/iceroot-network/sdk-go) | Pure-Go SDK with embedded WebAssembly core |
| [programs](https://github.com/iceroot-network/programs) | Public community programs, bounty record, monthly statements, and payout bindings (this repository) |

---

## Security, Contributing & License

- **Security:** See [SECURITY.md](SECURITY.md) for private vulnerability reporting and disclosure timelines.
- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [FORMAT.md](FORMAT.md).
- **License:** [Apache-2.0](LICENSE). See [NOTICE](NOTICE).
