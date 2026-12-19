# Security design

## Implemented in Sprint 1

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
| Production | OpenAPI/docs disabled; seed refuses to run |

## Known gaps (planned)

| Gap | Planned |
|---|---|
| OTP sign-in, admin MFA | Sprint 2 |
| Rate limiting beyond account lockout (IP, endpoint) | Sprint 2 (WAF + Redis if needed) |
| Owner initial password is set by an operator | Replace with OTP/invite flow in Sprint 2 |
| Application-level encryption for PAN/bank fields | With KYC (Sprint 4) |
| Private S3, signed URLs, KMS, Secrets Manager, least-privilege DB role | AWS sprint |
| Dependency scanning, container scanning | CI hardening sprint |
| Sessions are not extended or listed per user | Later |
