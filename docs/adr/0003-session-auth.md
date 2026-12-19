# ADR 0003: Server-side sessions in httpOnly cookies

Status: accepted. Opaque tokens, hashed at rest, revocable, same-origin via the Next.js proxy, CSRF header on writes.
Why not JWT: immediate revocation matters for a financial back office, and there is no cross-service token need yet.
Bearer tokens are accepted for tooling and tests. OTP and MFA build on this session model (Sprint 2).
