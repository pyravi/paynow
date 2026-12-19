# ADR 0004: Same-origin API proxy

Status: accepted. The browser calls `/api/v1/*` on the web origin; Next.js rewrites to the backend.
Benefits: first-party cookie, no CORS surface, backend not exposed to browsers directly.
Trade-off: the backend URL is fixed at web build time (`BACKEND_URL`). In AWS, CloudFront/ALB path routing can replace the rewrite.
