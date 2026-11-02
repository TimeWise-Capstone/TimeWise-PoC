/**
 * TimeWise — Planning API Client
 * M6.2A: Frontend/backend communication foundation
 *
 * Uses same-origin /api requests during development.
 * The Vite development server proxies these to FastAPI.
 */

const API_ROOT = "/api/v1";

async function requestJson(path, options = {}) {
  let response;

  try {
    response = await fetch(`${API_ROOT}${path}`, options);
  } catch {
    throw new Error(
      "Cannot reach the TimeWise API. Check that FastAPI is running.",
    );
  }

  const data = await response.json().catch(() => null);

  if (!response.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : `HTTP ${response.status}`;

    throw new Error(`TimeWise API request failed: ${detail}`);
  }

  if (data === null) {
    throw new Error("TimeWise API returned an invalid JSON response.");
  }

  return data;
}

export function getApiHealth() {
  return requestJson("/health");
}

export function generateDemoStudyPlan(request) {
  return requestJson("/demo/planning/generate", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(request),
  });
}
