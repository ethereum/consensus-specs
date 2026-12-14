# XMSS tests

A test type for leanXMSS signatures. Primarily geared towards verifying the
*integration* of any leanXMSS library. We do not recommend rolling your own
crypto or using an untested leanXMSS library. The vectors are generated with the
pyspec's own signing and verifying implementation, so they are integration
vectors, not independent cryptographic known answers.

The XMSS test suite runner has the following handlers:

- [`verify`](./verify.md)
