/**
 * TimeWise - student account status and self-registration.
 *
 *   getAccountStatus() -> "registered" | "unregistered"
 *   createAccount()    -> { registered: true, created: boolean }
 *
 * Both send the Auth0 access token. The backend creates the student
 * record from the verified token; the browser never supplies an ID.
 */

import { getAccessToken } from "./authClient.js";

const ACCOUNT_URL = "/api/v1/account";
const NOT_PROVISIONED = "Student account is not provisioned.";

async function call(method) {
  const token = getAccessToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};

  let response;
  try {
    response = await fetch(ACCOUNT_URL, { method, headers });
  } catch {
    throw new Error("Cannot reach the TimeWise API. Check that FastAPI is running.");
  }
  const data = await response.json().catch(() => null);
  return { response, data };
}

function failure(response, data) {
  const detail = typeof data?.detail === "string" ? data.detail : `HTTP ${response.status}`;
  const error = new Error(detail);
  error.status = response.status;
  return error;
}

export async function getAccountStatus() {
  const { response, data } = await call("GET");
  if (response.ok) return "registered";
  if (response.status === 403 && data?.detail === NOT_PROVISIONED) {
    return "unregistered";
  }
  throw failure(response, data);
}

export async function createAccount() {
  const { response, data } = await call("POST");
  if (!response.ok) throw failure(response, data);
  return data;
}
