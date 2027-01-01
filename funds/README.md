# Development and Ecosystem Funds

This folder is the public record of what the two funds do with the ROOT they receive from mainnet block rewards.

**Format available; records start after mainnet genesis.** The mainnet addresses of the funds are not published yet.

| Fund | Share of each block reward | Purpose |
| --- | ---: | --- |
| **Development Fund** | 5% | Continued operation and development of IceRoot by Mono Labs R&D LLC and its contributors |
| **Ecosystem Fund** | 5% | Support for the wider IceRoot ecosystem. It is not personal income of the founders |

[funds.json](funds.json) states the address, the share in basis points, the purpose and the [spending categories](#spending-categories) of each fund. An address of `null` is not published yet.

- The IceRoot team holds the keys. Each fund account is a 2-of-3 multisig account, so two of its three keys must sign. The key holders are not published yet.
- Both accounts start at zero. They hold no genesis allocation and receive no transaction fees.
- The API and the node call the payments to the funds `donations`.
- The protocol does not enforce how a fund spends its ROOT.

There is no ICO, presale or private sale, and no genesis ROOT is reserved for founders, shareholders or the team. Genesis allocations are not sold to fund Mono Labs; ROOT that the Development and Ecosystem Funds earn from block rewards may be sold to pay for their documented purposes. The use of a third-party service for such purposes does not constitute an endorsement, commercial listing partnership or commitment to support trading activity on that platform. Mono Labs does not establish a monetary valuation for ROOT, guarantee liquidity, maintain a market price or promise financial returns.

## Three kinds of records

| `kind` | What it states | Where it happens |
| --- | --- | --- |
| `transfer` | ROOT left the fund account | On the chain. Anyone can look up the transaction |
| `conversion` | ROOT was exchanged or sold for another asset | Outside the chain. The record is a statement by Mono Labs R&D LLC |
| `expenditure` | What the ROOT, or the asset received for it, paid for: a spending category and a recipient | On the chain when paid in ROOT, otherwise outside it |

**A deposit at an exchange is a transfer.** ROOT counts as converted only when a `conversion` record says so. A transfer on the chain does not show whether ROOT was sold elsewhere.

`sources` connects the records and states how much ROOT each step uses:

| Record | Draws on |
| --- | --- |
| `conversion` | A transfer to an exchange or to Mono Labs |
| `expenditure` | A transfer to a payee or to Mono Labs, or a conversion |

ROOT at an exchange therefore needs a `conversion` record before it can pay for anything. No record can use more ROOT than its source holds.

In the worked examples, [DF-0001](records/examples/DF-0001.json) deposits 1,000 ROOT at an exchange, [DF-0002](records/examples/DF-0002.json) converts 600 of them, and [DF-0003](records/examples/DF-0003.json) pays for servers with 400 of those 600. [EF-0001](records/examples/EF-0001.json) and [EF-0002](records/examples/EF-0002.json) show a payment made directly in ROOT.

## Records

One JSON file per record in `records/`, named by its id. Encoding, base units and timestamps follow [FORMAT.md](../FORMAT.md). [Schema](../schemas/fund-record.schema.json). Every field is present. One that does not apply is `null` or an empty list.

| Field | Meaning |
| --- | --- |
| `id` | `DF-` for the Development Fund or `EF-` for the Ecosystem Fund, and at least four digits |
| `fund`, `kind` | `development` or `ecosystem`, and one of the three kinds above |
| `at` | Block time of a transfer, or the time of a conversion or an expenditure |
| `amount` | ROOT in base units. An expenditure paid from a conversion states how much of the converted ROOT it used |
| `purpose` | What the ROOT is for |
| `related_party`, `relationship` | Required in every record. See [related parties](#related-parties) |
| `sources` | The records that the ROOT comes from, each with an amount. Empty for a transfer |
| `transfer` | Transaction id, height, fee, recipients and one destination: `payee`, `exchange` or `mono-labs` |
| `conversion` | The asset received. `amount_received` can be `null` |
| `expenditure` | Spending category and [recipient](#recipients-and-personal-data) |
| `evidence` | Public links, for example to the published work. Can be empty |
| `note` | An explanation or `null` |
| `cancelled` | `true` in a [correction](#corrections) that takes the record out of every total |

The recipients never include the fund account itself, because ROOT that returns to it has not left the fund.

- `payee`: the recipients receive the ROOT as payment. `expenditure` records must cover the full amount before the quarter is summarized. Records that name an address add up to no more than the transfer paid that address.
- `exchange`: an exchange or another conversion service.
- `mono-labs`: an account of Mono Labs R&D LLC.

For `exchange` and `mono-labs` no such deadline exists. Until a `conversion` or `expenditure` record names the ROOT, the public record does not say what happened to it. The summary of the quarter counts this ROOT as transferred, and neither as converted nor as spent.

## Related parties

`related_party` is `true` when the other side is Mono Labs R&D LLC or someone connected with it. The other side is the receiver of a transfer, whoever takes the ROOT in a conversion and the recipient of an expenditure. `relationship` then names the kind. It is `null` in every other record.

| `relationship` | The other side |
| --- | --- |
| `mono-labs` | Mono Labs R&D LLC |
| `founder` | A founder of Mono Labs |
| `shareholder` | A shareholder of Mono Labs |
| `team-member` | Another member of the team |
| `affiliate` | An organization or project connected with Mono Labs, a founder, a shareholder or a team member |

A genesis pool or the other fund counts as `mono-labs`, because Mono Labs operates these accounts. When several apply, use the first one in this table. A record holds one relationship, so pay related parties and others in separate transactions. An expenditure paid by a transfer to a payee has the same relationship as that transfer.

## Recipients and personal data

An `expenditure` names its recipient in one of three ways:

| `type` | `value` |
| --- | --- |
| `address` | A ROOT address that the chain already shows |
| `organization` | The name of a company, project or institution |
| `group` | `founders`, `team-members`, `contractors`, `suppliers`, `public-authorities`, `independent-developers`, `researchers` or `community-members` |

Never publish the name, contact details, country or account number of a private person, and do not link documents that contain them. When a business carries the name of a person, use a `group`. Texts and links refuse the character `@`. Combine payments for the same purpose in one record when a single payment would identify a person.

## Spending categories

| Development Fund | Covers |
| --- | --- |
| `company-operations` | Operating costs of Mono Labs R&D LLC |
| `software-engineering` | Software engineering |
| `compensation` | Compensation of founders and developers |
| `research` | Research and development |
| `security-engineering` | Security engineering |
| `infrastructure-hosting` | Infrastructure and hosting |
| `hardware-equipment` | Hardware and development equipment |
| `audits-reviews` | Independent audits and technical reviews |
| `maintenance` | Software maintenance |
| `legal-accounting-administration` | Legal, accounting and administrative costs connected with IceRoot |
| `other` | Other costs that benefit IceRoot, directly or indirectly |

| Ecosystem Fund | Covers |
| --- | --- |
| `independent-developers` | Independent developers |
| `integrations` | Third-party integrations |
| `developer-tools` | Developer tools |
| `infrastructure-initiatives` | Infrastructure initiatives |
| `community-initiatives` | Community initiatives |
| `education` | Educational resources |
| `ecosystem-expansion` | Expansion of the ecosystem |
| `research-collaborations` | Research collaborations |
| `public-goods` | Public goods |
| `other` | Other initiatives for the long-term sustainability of IceRoot |

## Corrections

A merged record or summary is not edited or removed. CI compares every pull request with its base and refuses such a change. Until the merge, the pull request can still edit what it adds.

To correct `DF-0001`, add `DF-0001-2` with the complete corrected content and a `note` that says what changed. The next correction is `DF-0001-3`. The newest revision counts, and other records keep naming `DF-0001`. A correction keeps the `kind`: cancel a record of the wrong kind and add a new one. When a new or corrected record falls into a quarter that already has a summary, add a revision of that summary in the same change, and of every later summary whose balance changes.

## Summaries by quarter

One JSON file per fund and UTC calendar quarter in `summaries/`, for example `DF-2030-Q1`. [Schema](../schemas/fund-summary.schema.json). [Worked example](summaries/examples/DF-2030-Q1.json). The first summary covers the quarter of mainnet genesis and opens at zero. The others follow without a gap.

A summary lists every record of its quarter. `transferred`, `fees`, `converted`, `spent` by category and the `related_party` part of each kind must equal the sums of these records. The same ROOT can appear as transferred, converted and spent, so never add these three totals together. The balance must add up as well:

```text
closing_balance = opening_balance + block_rewards + other_received - transferred - fees - other_fees
```

`prepared_at` lies after the end of the quarter. `last_height` is the last block of the quarter, so anyone can compare `block_rewards` and `closing_balance` with the chain. `other_received` covers returned deposits and ROOT that others send to the fund. `other_fees` covers transactions that transfer nothing, such as a key change. A `note` explains both.

## Checks

```sh
python3 scripts/funds.py
python3 scripts/funds.py --examples
python3 scripts/funds.py --base <full-base-commit-hash>
```

The checks are offline. They compare structure, sums, dates and references. They do not contact the chain, prove a balance or a conversion, or notice a payment or a related party that nobody recorded. Reviewers compare transactions, amounts and balances with the chain before they merge. If a record is missing or wrong, [open an issue](https://github.com/iceroot-network/programs/issues).
