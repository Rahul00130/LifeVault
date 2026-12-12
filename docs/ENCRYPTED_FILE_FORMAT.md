# Encrypted file format v1

The stream is one AES-256-GCM message. It has a 25-byte header followed by exactly the declared ciphertext length and a 16-byte final tag. The header contains ASCII LVDF, one format byte (1, AES-256-GCM), unsigned big-endian 64-bit plaintext length and a 12-byte random nonce. AAD consists of the format and purpose prefix, fixed-width owner, document and version UUID bytes, and the complete exact header.

The implementation authenticates the final tag before yielding a private plaintext stage. Truncation, trailing bytes, reordering, duplication and same-size substitutions fail. An empty byte stream still has a header and tag. The service-backed database path enforces a nonempty document, matching the existing database constraint. No per-chunk nonces are needed because block reads are incremental operations in the same message. Each new encryption independently generates a fresh 256-bit DEK.

The implementation caps files at 100 MiB, uses 256 KiB default blocks and admits two concurrent stream operations per worker. This is an internal format with an explicit review gate for future format changes. Wrapped DEK serialization is the 12-byte nonce followed by a 32-byte encrypted key and the 16-byte tag. The wrap AAD binds the same immutable document context and the KEK identifier.
