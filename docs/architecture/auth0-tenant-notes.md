# Auth0 tenant configuration notes

These are the Auth0 Dashboard settings the TimeWise backend verifier
(`backend/app/security/oidc_tokens.py`) depends on. The verifier is
provider-neutral but strict, so the tenant has to be configured to match
its expectations instead of the other way around.

## API

1. Dashboard -> Applications -> APIs -> Create API.
2. Name: `TimeWise API`.
3. Identifier: a stable URL this project controls, for example
   `https://api.timewise.app`. This exact value becomes the `aud` claim
   on every access token Auth0 issues for this API, and must be set in
   `TIMEWISE_OIDC_AUDIENCE`.
4. Signing Algorithm: `RS256` (default). Do not switch to HS256.
5. Settings -> Access Token Profile: set to `RFC 9068`. This is the
   setting that makes Auth0 add `"typ": "at+jwt"` to the access token
   header, which is required by the verifier.

## Application

1. Dashboard -> Applications -> Applications -> Create Application.
2. Type: `Single Page Application` (the TimeWise frontend is a Vite
   React SPA).
3. Allowed Callback URLs: the deployed frontend origin plus
   `/auth/callback`, and for local dev `http://localhost:5173/auth/callback`.
4. Allowed Logout URLs: the deployed frontend origin and
   `http://localhost:5173` for local dev.
5. Advanced -> Grant Types: Authorization Code + Refresh Token.
   The SPA uses PKCE; no client secret is stored in the frontend.

## Environment variables for the backend

The backend only needs the three operator-supplied values enforced by
`OIDCResourceConfiguration.from_environment`:

- `TIMEWISE_OIDC_ISSUER` -> `https://<tenant>.<region>.auth0.com/`
  (keep the trailing slash; Auth0's `iss` claim includes it).
- `TIMEWISE_OIDC_AUDIENCE` -> the API Identifier from step 3 above.
- `TIMEWISE_OIDC_JWKS_URI` -> `<issuer>.well-known/jwks.json`.

Put these in `backend/.env`. See the Auth0 section of
`backend/.env.example` for the template.

## Why these settings

The verifier at `backend/app/security/oidc_tokens.py` rejects any token
whose header `typ` is not in `{"at+jwt", "application/at+jwt"}`, whose
`alg` is not `RS256`, or whose `aud` does not match the configured
audience. Auth0 satisfies all three only when the API's Access Token
Profile is set to `RFC 9068`; the default profile uses `typ: JWT` and
would be rejected. There is no code change needed on the backend side
when this is configured correctly.
