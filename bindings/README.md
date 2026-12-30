# Bindings

One `LINK-<numeric GitHub id>-<revision>.json` file records one signed link. [Schema](../schemas/binding.schema.json). [Worked example](examples/LINK-9999999999-0001.json). [Real-format example](examples/LINK-9999999998-0001.json), signed with the Go SDK.

Follow the [claim and approval steps](../BOT.md#claim-comments) on the source issue or pull request. Use the same GitHub account and your existing testnet account. Use exactly this message, with a UTC timestamp and no final newline:

```text
IceRoot GitHub link v1
GitHub user id: <numeric id>
Account: <testnet address>
Date: <YYYY-MM-DDTHH:MM:SSZ>
```

Use the wallet's message-signing function (`signMessage`) and check the exact text. Copy the returned address into `testnet_address` and the public key into `public_key`. Include the signature and exact message, never recovery words or a private key. Post a new, unedited comment on the same bounty-labelled item.

```text
/bounty link
{"testnet_address":"<testnet address>","signed_at":"<UTC signature time>","message":"<exact message with JSON newline escapes>","public_key":"<public key>","signature":"<message signature>"}
```

The message timestamp must match `signed_at` and must not be later than the GitHub post's recorded creation time. The seven-day wait starts from GitHub's publication time, not the signed timestamp. The bot never rewrites a signed message.

`posted_at` is the public post time; `effective_at` is exactly seven days later. New and changed links both wait seven days. A changed link gets a new id and points to `previous`; keep the old record. A pending change blocks preparation from a stale link until reviewed. The same link posted again, for example on another rewarded item, is not a change: the bot records nothing and the wait of the first post goes on. A link that fails its review becomes `revoked` with a `revoked_at` time and without `verification`; from that time it no longer blocks the older link, and a corrected link needs a new signature. Revoked links have a `revoked_at` time and cannot be used for payments at or after it. Older settled payments retain their historical binding evidence.

Real ML-DSA-65 values are long: the SDK returns a public key of 3,904 hexadecimal characters and a signature of 6,618 (Base64 would need 2,604 and 4,412). The schema therefore allows up to 8,192 characters for `public_key` and 16,384 for `signature`, which also fits the 65,536-character GitHub comment limit with the rest of the post. The real-format example above was made once with a fresh disposable testnet account on the official testnet identity, and a test sends it through the whole collector.

The bot imports the link as `pending` when it accepts the claim or scans an already recorded source. If neither record appears, check the [approval and label checklist](../BOT.md#claim-comments). A reviewer must verify authorship, exact message, signature and derived testnet address and record evidence before `verified`. The first example's signature is fictional and demonstrates structure only; the real-format example is a genuine signature by a throwaway key that holds nothing. [BOT.md](../BOT.md#binding-verification-boundary) states the current verification limitation.

After the effective time, an ordinary testnet transaction from that account binds the mainnet address with `iceroot:bind:v1 <mainnet address>`. The `mainnet` field records its address, transaction id, UTC time, exact memo and evidence. Review its signature, sender and finality. The latest valid transaction before the announced deadline counts. The deadline is not published yet. Rewards without a verified binding stay unpaid; the disposition of bounty rewards unbound at the deadline is not decided yet.

## Verifying a link

The reviewer's check can be run offline with the [Go SDK](https://github.com/iceroot-network/sdk-go). [scripts/verify_link.go.txt](../scripts/verify_link.go.txt) is a small program that uses only the SDK's public API. Copy it to `main.go` in a new module that requires `github.com/iceroot-network/sdk-go` (a `replace` to a local checkout works), and give it the testnet `network.json` from the node release:

```sh
go run . verify -network network.json -github-id <numeric id> < link.json
```

`link.json` is the JSON payload of the post, or the binding record. The command checks that the message is exactly the documented text for that GitHub id and address, that the public key derives that address on the chain, and that the ML-DSA-65 signature verifies. It prints `link verified` or exits non-zero. A passing check is still only evidence: the reviewer also confirms the GitHub author, then records the result in the binding's `verification` field. `go run . generate -network network.json -github-id <id> -date <UTC time>` makes a fresh throwaway account and prints a matching payload for tests.
