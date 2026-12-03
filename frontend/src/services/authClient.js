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
// Default to the local-demo bypass during `npm run dev`; production
// builds (and any explicit VITE_AUTH_MODE=oidc) fall back to the real
// Auth0 flow.
const AUTH_MODE = import.meta.env?.VITE_AUTH_MODE
  || (import.meta.env?.DEV ? "local-demo" : "");
const LOCAL_DEMO = AUTH_MODE === "local-demo";
// A 32+ char placeholder that satisfies RequireAuth and withAuth. The
// Vite dev proxy overwrites the Authorization header with the real
// TIMEWISE_DEMO_TOKEN before the request reaches FastAPI, so this
// string is never trusted server-side.
const LOCAL_DEMO_TOKEN = "local-demo-" + "placeholder".repeat(3);
const REDIRECT_PATH = "/auth/callback";

const STORAGE_TOKEN = "timewise.auth.access_token";
const STORAGE_EXPIRES = "timewise.auth.expires_at";
const STORAGE_VERIFIER = "timewise.auth.pkce_verifier";
const STORAGE_STATE = "timewise.auth.state";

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
  if (LOCAL_DEMO) return LOCAL_DEMO_TOKEN;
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

export async function beginLogin() {
  if (LOCAL_DEMO) {
    window.location.assign("/");
    return;
  }
  assertConfigured();
  const verifier = randomUrlSafe(32);
  const challenge = await sha256Base64Url(verifier);
  const state = randomUrlSafe(16);

  sessionStorage.setItem(STORAGE_VERIFIER, verifier);
  sessionStorage.setItem(STORAGE_STATE, state);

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

  window.location.assign(`https://${DOMAIN}/authorize?${params}`);
}

export async function completeLogin(searchParams) {
  assertConfigured();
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
}

export function logout() {
  if (typeof sessionStorage !== "undefined") {
    sessionStorage.removeItem(STORAGE_TOKEN);
    sessionStorage.removeItem(STORAGE_EXPIRES);
    sessionStorage.removeItem(STORAGE_VERIFIER);
    sessionStorage.removeItem(STORAGE_STATE);
  }

  if (LOCAL_DEMO) {
    window.location.assign(window.location.origin);
    return;
  }
  if (!DOMAIN || !CLIENT_ID) {
    return;
  }
  const params = new URLSearchParams({
    client_id: CLIENT_ID,
    returnTo: window.location.origin,
  });
  window.location.assign(`https://${DOMAIN}/v2/logout?${params}`);
}
