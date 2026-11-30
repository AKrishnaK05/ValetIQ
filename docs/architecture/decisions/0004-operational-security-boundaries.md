# Operational security boundaries

Phase 3 keeps staff bearer JWTs and account-free customer tickets. Protected customer routes accept the bearer only in the header, and customer tokens are stored as SHA-256 digests. Active custody does not time out automatically. After completion the default feedback window is 48 hours. Recovery requires a scoped admin, venue PIN and documented claimant/custody check. An admin may revoke a completed credential without reopening custody. Only an active custody credential can be replaced. Old stored tickets retain their value after digest migration and need the header transport.

WebSocket minting uses the same live REST authorization. A 30-second single-use capability is carried in the second WebSocket subprotocol value. Redis GETDEL consumes it. Established connections check account and resource state periodically and enforce credential expiry. This trades an extra round trip for avoiding long-lived credentials in the handshake URL.

Facility ownership is explicit. Legacy blank ownership stays platform-managed and new tenant facilities remain owned by their creator's venue. Shared links grant aggregate visibility and authorized use without inventory administration. Legacy customer rows remain intact and are read-only for editing purposes. New intake creates separate venue-local customer records.

The API serves private media from the existing volume. Original legitimate image paths use an authenticated compatibility route. New images are bounded, decoded and re-encoded without metadata. Retention remains an operator policy. Phase 3 performs no automatic deletion.

The venue lock simplifies workload and session concurrency while retaining shared-slot protections across venues. Reminder claiming uses short PostgreSQL transactions and skips contested rows. The in-app notification and sent state are one transaction with stable IDs. A crash before commit leaves work scheduled. A crash after commit can lose the ephemeral realtime hint, and the customer can refetch durable notifications. External delivery and Kafka acknowledgement are separate work.
