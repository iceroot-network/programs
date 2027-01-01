# Bounty record

One file per report or contribution, named by its reserved entry id. [Schema](../schemas/bounty.schema.json). [Worked example](examples/DEV-0001.json).

Store the public source, numeric claimant id, maintainer rating evidence, claim URL, arrival and recording times, amount, related-party disclosure and review status. Accepted payable records reference an entry with the same id and amount. Credit-only records appear in their recorded month's statement. Rejected and duplicate records have no entry. A duplicate names the original public source and receives no entitlement even though its rating amount is retained for context.

- `rate_basis_at` is the earliest verified UTC arrival of the report or pull request. For a security report, verify the original private submission time. The table at arrival determines the amount unless the task has a posted offer. The timestamp stays fixed across revisions.
- `recorded_at` is the later of the claim's last update and verified completion. It must be at or after arrival and match the entry's `earned_at`. For security reports, advisory publication must fall between arrival and recording. See [rates and cap priority](../BOT.md#rates-and-cap-priority).

Security records require a published advisory and confirmation that the report was private first. Only one accepted, paid or credited reward may use an advisory id, regardless of case. Duplicate records, rejected records and cancelled entries do not count. Do not put unpublished reports, severity hints or reserved security payments in a public file. Preserve ids and source identity. Mark final rewards `paid` or `credited` alongside the matching entry. For monthly payouts, use the entry id to find the payment in the [monthly statement](../statements/).
