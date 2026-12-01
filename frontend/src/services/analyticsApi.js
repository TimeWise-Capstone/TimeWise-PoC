/**
 * TimeWise - FA3 Analytics API client.
 *
 * Reads consolidated analytics from the backend and exposes a small
 * put/get for reminder preferences. Every call sends the Auth0 bearer
 * token injected by authClient.js.
 */

import { getAccessToken } from "./authClient.js";

const ROOT = "/api/v1/analytics";

function withAuth(options) {
  const headers = new Headers(options.headers || {});
  const token = getAccessToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return { ...options, headers };
}

async function requestJson(path, options = {}) {
  let response;
  try {
    response = await fetch(`${ROOT}${path}`, withAuth(options));
  } catch {
    throw new Error(
      "Cannot reach the TimeWise analytics API. Check that FastAPI is running.",
    );
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : `HTTP ${response.status}`;
    const error = new Error(`Analytics API request failed: ${detail}`);
    error.status = response.status;
    throw error;
  }
  if (data === null) {
    throw new Error("Analytics API returned an invalid JSON response.");
  }
  return data;
}

export function getAnalyticsAvailability() {
  return requestJson("/availability");
}

export function getStudyTimeSummary() {
  return requestJson("/study-time-summary");
}

export function getPlanAdherence() {
  return requestJson("/plan-adherence");
}

export function getStudyStreak() {
  return requestJson("/study-streak");
}

export function getActivityHeatmap() {
  return requestJson("/activity-heatmap");
}

export function getRecoveryNotice() {
  return requestJson("/recovery-notice");
}

export function getReminderPreferences() {
  return requestJson("/reminder-preferences");
}

export function saveReminderPreferences(preferences) {
  return requestJson("/reminder-preferences", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(preferences),
  });
}
