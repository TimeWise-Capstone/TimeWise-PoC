/**
 * TimeWise - Auth0 client (OAuth 2.0 Authorization Code + PKCE).
 *
 * This client is deliberately framework-free: it only knows how to drive
 * an Authorization Code + PKCE flow against an Auth0 tenant and keep the
 * resulting access token in sessionStorage so the API layer can send it
 * on every request. No client secret is embedded.
 *
 * Configuration comes from Vite env vars at build time:
 *   VITE_AUTH0_DOMAIN     e.g. "timewise-prod.us.auth0.com"
 *   VITE_AUTH0_CLIENT_ID  the SPA application client_id
 *   VITE_AUTH0_AUDIENCE   the API Identifier (goes in the "aud" claim)
 *
 * The backend verifier is strict on the access token's issuer and
 * audience, so these three values must match the Auth0 tenant exactly.
 */

const DOMAIN = import.meta.env?.VITE_AUTH0_DOMAIN || "";
const CLIENT_ID = import.meta.env?.VITE_AUTH0_CLIENT_ID || "";
const AUDIENCE = import.meta.env?.VITE_AUTH0_AUDIENCE || "";
const REDIRECT_PATH = "/auth/callback";

const STORAGE_TOKEN = "timewise.auth.access_token";
const STORAGE_EXPIRES = "timewise.auth.expires_at";
const STORAGE_VERIFIER = "timewise.auth.pkce_verifier";
const STORAGE_STATE = "timewise.auth.state";
const STORAGE_INTENT = "timewise.auth.intent";
const STORAGE_RETURN_TO = "timewise.auth.return_to";

// One token exchange per authorization code. React StrictMode runs the
// callback effect twice in development, and the second run would otherwise
// find the PKCE state already consumed and report a false failure.
let pendingExchange = null;

function assertConfigured() {
  if (!DOMAIN || !CLIENT_ID || !AUDIENCE) {
    throw new Error(
      "Auth0 is not configured. Set VITE_AUTH0_DOMAIN, " +
        "VITE_AUTH0_CLIENT_ID and VITE_AUTH0_AUDIENCE.",
    );
  }
}

function randomUrlSafe(byteLength) {
  const buf = new Uint8Array(byteLength);
  crypto.getRandomValues(buf);
  let base64 = btoa(String.fromCharCode(...buf));
  return base64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function sha256Base64Url(text) {
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  const asBytes = new Uint8Array(digest);
  let base64 = btoa(String.fromCharCode(...asBytes));
  return base64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function redirectUri() {
  return `${window.location.origin}${REDIRECT_PATH}`;
}
export function getAccessToken() {
  if (typeof sessionStorage === "undefined") return null;
  const token = sessionStorage.getItem(STORAGE_TOKEN);
  const expiresAt = Number(sessionStorage.getItem(STORAGE_EXPIRES) || 0);
  if (!token || !expiresAt || Date.now() >= expiresAt) {
    return null;
  }
  return token;
}

export function isAuthenticated() {
  return getAccessToken() !== null;
}

function safeReturnTo(value) {
  // Only same-app paths; never an absolute or protocol-relative URL.
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//")) {
    return "/";
  }
  return value;
}

/**
 * Redirect to Auth0 Universal Login.
 *   signup:   open the sign-up screen; the callback then creates the
 *             TimeWise account with POST /api/v1/account.
 *   returnTo: in-app path to land on after sign-in.
 */
export async function beginLogin({ signup = false, returnTo = "/" } = {}) {
  assertConfigured();
  const verifier = randomUrlSafe(32);
  const challenge = await sha256Base64Url(verifier);
  const state = randomUrlSafe(16);

  sessionStorage.setItem(STORAGE_VERIFIER, verifier);
  sessionStorage.setItem(STORAGE_STATE, state);
  sessionStorage.setItem(STORAGE_INTENT, signup ? "signup" : "login");
  sessionStorage.setItem(STORAGE_RETURN_TO, safeReturnTo(returnTo));

  const params = new URLSearchParams({
    response_type: "code",
    client_id: CLIENT_ID,
    redirect_uri: redirectUri(),
    scope: "openid profile email offline_access",
    audience: AUDIENCE,
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
  if (signup) {
    params.set("screen_hint", "signup");
  }

  window.location.assign(`https://${DOMAIN}/authorize?${params}`);
}

/**
 * Exchange the callback code for tokens. Resolves to
 * { intent: "login" | "signup", returnTo } so the caller can finish
 * account setup. Repeated calls for the same code share one exchange.
 */
export function completeLogin(searchParams) {
  const code = searchParams.get("code");
  if (pendingExchange && pendingExchange.code === code) {
    return pendingExchange.promise;
  }
  const promise = exchangeCode(searchParams);
  pendingExchange = { code, promise };
  return promise;
}

async function exchangeCode(searchParams) {
  assertConfigured();
  const intent = sessionStorage.getItem(STORAGE_INTENT) === "signup" ? "signup" : "login";
  const returnTo = safeReturnTo(sessionStorage.getItem(STORAGE_RETURN_TO));
  sessionStorage.removeItem(STORAGE_INTENT);
  sessionStorage.removeItem(STORAGE_RETURN_TO);

  const providerError = searchParams.get("error");
  if (providerError) {
    sessionStorage.removeItem(STORAGE_STATE);
    sessionStorage.removeItem(STORAGE_VERIFIER);
    const description = searchParams.get("error_description");
    throw new Error(description || `Auth0 returned an error (${providerError}).`);
  }

  const code = searchParams.get("code");
  const state = searchParams.get("state");
  const savedState = sessionStorage.getItem(STORAGE_STATE);
  const verifier = sessionStorage.getItem(STORAGE_VERIFIER);

  sessionStorage.removeItem(STORAGE_STATE);
  sessionStorage.removeItem(STORAGE_VERIFIER);

  if (!code || !state || state !== savedState || !verifier) {
    throw new Error("Auth0 callback is missing or has an invalid state.");
  }

  const response = await fetch(`https://${DOMAIN}/oauth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code",
      client_id: CLIENT_ID,
      code,
      redirect_uri: redirectUri(),
      code_verifier: verifier,
    }),
  });

  if (!response.ok) {
    throw new Error(`Auth0 token exchange failed (HTTP ${response.status}).`);
  }

  const payload = await response.json();
  const expiresIn = Number(payload.expires_in || 0);
  if (!payload.access_token || !expiresIn) {
    throw new Error("Auth0 did not return a valid access token.");
  }

  sessionStorage.setItem(STORAGE_TOKEN, payload.access_token);
  sessionStorage.setItem(
    STORAGE_EXPIRES,
    String(Date.now() + expiresIn * 1000),
  );
  return { intent, returnTo };
}

export function logout() {
  sessionStorage.removeItem(STORAGE_TOKEN);
  sessionStorage.removeItem(STORAGE_EXPIRES);
  sessionStorage.removeItem(STORAGE_VERIFIER);
  sessionStorage.removeItem(STORAGE_STATE);
  sessionStorage.removeItem(STORAGE_INTENT);
  sessionStorage.removeItem(STORAGE_RETURN_TO);
  pendingExchange = null;

  if (!DOMAIN || !CLIENT_ID) {
    return;
  }
  const params = new URLSearchParams({
    client_id: CLIENT_ID,
    returnTo: window.location.origin,
  });
  window.location.assign(`https://${DOMAIN}/v2/logout?${params}`);
}
