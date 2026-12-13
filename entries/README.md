# Entries

One `<CODE>-<number>.json` file represents one payment entitlement. [Schema](../schemas/entry.schema.json). [Monthly payment example](examples/DEV-0001.json). [Genesis credit example](examples/DEV-0002.json).

Record the program, exact amount, evidence, earning time, budget period and related-party declaration. An accepted bounty references its permanent numeric GitHub account. The corresponding bounty file uses this same id and is not counted twice. Retain cancelled entries unchanged. They reserve no budget and need no approval when a contributor joins the team. Team exclusion applies to new claims and active proposals. A person who joins the team later keeps rewards that were already approved or paid.

Before binding, payment, fingerprint, memo and binding id are null. After verification, set the pool address, ordered recipient amounts, binding reference, fingerprint and memo together. [FORMAT.md](../FORMAT.md) defines their bytes and states. Record the merged listing approval before setting `earned`, `bound` or `approved`. A transaction receipt belongs only on a paid entry. Never use example addresses for a live entry.
