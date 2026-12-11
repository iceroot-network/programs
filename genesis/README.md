# Program rewards at genesis

One manifest file per reviewed set of genesis credits. [Schema](../schemas/genesis.schema.json). [Worked example](examples/GENESIS-EXAMPLE.json).

Each credit references a bound pre-mainnet entry, its pool, recipients, amount and payment fingerprint. Genesis has no payout transaction, so a credit has no transaction memo. The manifest SHA-256 is computed as specified in [FORMAT.md](../FORMAT.md). Publish the frozen hash with the genesis materials. Deduct these credits from their program pools' genesis balances.

These manifests describe program rewards, not the full genesis supply allocation. The participation split, cutoff and binding deadline are not decided here. The genesis builder must account separately for participation and the rest of the distribution. An unpublished security advisory cannot have an entry or credit; it waits for a later monthly run. No rule is assumed for bounty rewards still unbound at the deadline.

Generate a draft with `scripts/prepare.py --genesis <id> --cutoff <UTC time> --output <new file>`. Review all bindings and allocations before freezing. A frozen manifest and credited entries are immutable in history checks. Marking a file frozen does not deploy or construct a chain. The validator also refuses to freeze a manifest, even one without credits, before the mainnet time and binding deadline are published and the cutoff is not after mainnet. If an empty manifest was frozen by mistake, a pull request may set it back to `draft` (a frozen manifest without credits settles nothing, so history checks allow the change); a manifest with credits stays immutable.

Preparation leaves out entries approved after the cutoff and names them as deferred. One limit remains outside this repository: the node's distribution builder takes one line per recipient and pool, so a person who earned from two pools (for example a security and a developer reward) needs one aggregate recipient credit with separate pool debits. Credits here stay one per entry; the mapping from each entry to such an aggregate has to be made by the genesis builder step, and is not published yet.
