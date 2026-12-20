# Security design

## Implemented in Sprints 1 and 2

| Control | Detail |
|---|---|
| Password storage | Argon2id; minimum 12 characters for owner passwords |
| Sessions | random 256-bit token, only the hash stored, 8-hour expiry, server-side revocation on logout |
| Cookie | httpOnly, SameSite=Lax, `Secure` required in production (startup fails otherwise) |
| CSRF | cookie-authenticated writes must send `X-Requested-With: bbps-web`, in addition to SameSite |
| Enumeration | identical response for unknown email and wrong password; dummy hash keeps timing similar |
| Lockout | 5 failures within 15 minutes blocks sign-in (HTTP 429), even with the correct password |
| Authorization | permission checks on every admin route; tenant scoping on merchant data; 404 for other tenants |
| Audit | append-only, with request id and IP; secrets never recorded |
| Headers | nosniff, frame deny, no-referrer, no-store on API responses |
| Production | OpenAPI/docs disabled; seed refuses to run; startup refuses unsafe settings (mock captcha, OTP dev echo, default secret key) |
| Merchant OTP | 6 digits, 5-minute expiry, single use, 5 attempts per challenge, 30 s resend cooldown, per-user and per-IP hourly send limits; stored as keyed hash, never logged |
| Captcha | verified server-side before the password is checked; fails closed if the provider is unreachable |
| Rate limiting | account lockout, per-IP failure limits and OTP send limits stored in PostgreSQL (no Redis needed yet) |

## Known gaps (planned)

| Gap | Planned |
|---|---|
| No real SMS provider is connected (only a console sender that never logs the code) | When a provider is chosen: add an adapter, then set `OTP_LOGIN_ENABLED=true` safely in production |
| Captcha providers are implemented and unit-tested with mocked responses, not exercised against live provider endpoints | Verify with real keys in staging |
| Rate limits live in PostgreSQL | Move to WAF + Redis if load requires it |
| Application-level encryption for PAN/bank fields | With KYC (Sprint 4) |
| Private S3, signed URLs, KMS, Secrets Manager, least-privilege DB role | AWS sprint |
| Dependency scanning, container scanning | CI hardening sprint |
| No session list / idle timeout / revoke-all | Later |
