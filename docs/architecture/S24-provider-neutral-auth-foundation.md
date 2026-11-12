# S24 — Provider-neutral production authentication foundation

Status: **S24.4 verification module only; NOT a complete production login system**.

## Motivation

All four functional areas depend on a trusted current-student identity. The
M8 local-development bearer-token configuration is not suitable for public
accounts. S24 aims to preserve the existing FastAPI dependency contract
(`get_current_student_id`) while replacing the development-only mechanism in
a later, separately tested integration.

## S24.4 scope (this change)

- Adds a standalone strict JWT OAuth access-token verifier (`app.security.oidc_tokens`).
- Pins **RS256** rather than trusting the token's `alg` header.
- Verifies the cryptographic signature against a server-configured JWKS URI,
  with bounded network timeout and cached JWKS.
- Requires a configured issuer and API audience; verifies `iss`, `aud`,
  `exp`, `iat`, and a nonempty `sub`; validates `nbf` when present.
- Requires RFC 9068-style access-token type (`at+jwt` or
  `application/at+jwt`) to avoid accepting ordinary OIDC ID tokens.
- Rejects token-directed key URLs (`jku`, `x5u`) and unsupported critical headers.
- Returns an external `(issuer, subject)` identity; it **never** interprets an
  arbitrary user-supplied UUID as a TimeWise student ID.
- Adds an offline security regression suite using randomly generated test keys.
- Documents configuration without storing real keys or credentials.

The following trusted process environment variables will be required when
this verifier is wired to the production authentication dependency:

```
TIMEWISE_OIDC_ISSUER=https://identity.example.org/tenant
TIMEWISE_OIDC_AUDIENCE=https://api.example.org
TIMEWISE_OIDC_JWKS_URI=https://identity.example.org/tenant/keys
```

These values are **illustrative placeholders** and must match the chosen
identity provider's actual issuer, access-token audience, and JWKS metadata.
The JWKS URI is administrator-provided, never taken from untrusted JWT headers.

## Explicit limitations

This change does **not** enable authentication in production. The existing
`auth.py` continues to fail closed outside local-demo mode. No existing
API route or Vite proxy is changed. The existing demo endpoint remains in
place and will need a production exposure policy before public deployment.

Next phases need review and implementation of:

1. A constrained external identity mapping `(issuer, sub) -> student UUID` with
   migration, ownership and provisioning policy.
2. FastAPI dependency integration, preserving authenticated student scoping.
3. A browser sign-in flow with Authorization Code + PKCE, safe bearer token
   transport, login/logout, and renewal behavior.
4. Identity-provider-specific profiles where required. **Amazon Cognito's
   default access tokens do not necessarily use RFC 9068 `aud`/`typ` claims**;
   a documented adapter is required instead of accepting ID tokens or
   globally weakening checks.
5. Deployment controls: HTTPS, secret storage, CORS/origin routing, demo API
   exposure, and real provider integration tests.

### Integration contract for FA1–FA4

Functional-area routes should keep obtaining the internal student UUID through
`Depends(get_current_student_id)` and should filter every data access by that
UUID. Do not trust client-supplied student identifiers for authorization.
When S24 mapping is implemented, FA1–FA4 domain logic should not require
provider-specific knowledge.
