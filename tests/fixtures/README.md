# Offline payment example

[payments.json](payments.json) is an unmodified unsigned export from three synthetic program entries. Use it unchanged in offline tests only. All addresses come from public test vectors. Never fund these accounts or submit a transaction.

The accounts are the [Go SDK public vectors](https://github.com/iceroot-network/sdk-go/blob/prod/testdata/vectors/ac-keys.json) encoded with the `ice` Bech32m prefix. The campaigns sender is `account/alice`, the community sender is `account/carol`, and the recipients are `account/bob2` and `account/bob`.

Compare decoded rows with [payments-expected.json](payments-expected.json). Check senders, recipient order, exact base units and memo bytes. Sum principal by pool, excluding any rehearsal fees. The campaigns rows together debit 26,000,000,000,000,000,001 base units. The community row debits 7,100,000,000,000,000,000.

Run `python3 -m unittest discover -s tests -p test_payment_export.py` to recreate the export in memory and compare its bytes and fields. The records, approvals and addresses are illustrative. No chain identity, fee, nonce or signing material is supplied by Programs.
