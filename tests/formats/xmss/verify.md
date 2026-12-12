# Test format: XMSS verify signature

Verify the signature against the given one pubkey and one message.

## Test case format

The test data is declared in a `data.yaml` file:

```yaml
input:
  pubkey: bytes36 -- the pubkey
  message: bytes36 -- the message
  signature: bytes -- the signature to verify against pubkey and message
output: bool  -- VALID or INVALID
```

All byte(s) fields are encoded as strings, hexadecimal encoding, prefixed with
`0x`.

A valid signature is 1894 bytes, the length of the spec's `XMSSSignature`. The
signature field is a raw byte string, not a typed `XMSSSignature`: the
wrong-length case supplies 1893 bytes, which a typed client cannot decode. A
typed client maps that decode rejection to `false` before verification, so the
case keeps its check without claiming the spec's typed `xmss_verify` accepts its
input.

## Notes

leanXMSS keys sign once at each leaf, and a signature carries the index of the
leaf it was made at in its first four bytes, little-endian. The vectors are
produced with the pyspec test keys, through `xmss.Sign` and `xmss.Verify`: each
test key is pruned to the leaves from `xmss.TEST_KEY_FIRST_LEAF` to
`xmss.TEST_KEY_FIRST_LEAF + xmss.TEST_KEY_LEAVES - 1`, so valid signatures are
made at one of those leaves. The beyond-the-key case names a leaf just past that
pruned signer range, which the verifier rejects; the range is a property of the
pruned test keys, not of the protocol, whose leaves span all 32 bits. The case
passes for any verifier that rejects a signature whose leaf does not match the
key, whether it checks the signer's range or rejects the mismatch while
verifying, so it does not isolate a range check of its own.

These are integration vectors, generated and checked with the same pyspec
implementation, not independent cryptographic known answers.
