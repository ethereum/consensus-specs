# Test format: XMSS verify signature

Verify the signature against the given one pubkey and one message.

## Test case format

The test data is declared in a `data.yaml` file:

```yaml
input:
  pubkey: bytes40 -- the pubkey
  message: bytes40 -- the message
  signature: bytes -- the signature to verify against pubkey and message
output: bool  -- VALID or INVALID
```

All byte(s) fields are encoded as strings, hexadecimal encoding, prefixed with
`0x`.

A valid signature is 2264 bytes, the length of the spec's `XMSSSignature`. The
signature field holds raw bytes, so the wrong-length case can supply 2263 bytes;
a client that decodes it into a typed `XMSSSignature` reports `false` when the
decoding fails.

## Notes

A signature carries the index of its leaf in its first four bytes,
little-endian. The vectors are produced with the pyspec test keys, each pruned
to the leaves from `xmss.TEST_KEY_FIRST_LEAF` to
`xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1`. The beyond-the-key case
renames the leaf of a valid signature to the one just past that range, so the
signature no longer verifies at the leaf it names.

These are integration vectors, generated and checked with the same pyspec
implementation, not independent cryptographic known answers.
