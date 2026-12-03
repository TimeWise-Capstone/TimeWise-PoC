/**
 * TimeWise — FA4 Resource Recommendation API Client
 *
 * Request Learning Resources: recommendations and feedback.
 *
 * Uses same-origin /api requests. In local development the Vite
 * proxy attaches authentication; never embed a bearer token here.
 *
 * Course and task options come from the shared planningApi.js
 * (listCourses, listAcademicTasks); they are not duplicated here.
 */

import { getAccessToken } from "./authClient.js";

const API_ROOT = "/api/v1/resources";

function withAuth(options) {
  const token = getAccessToken();
  if (!token) return options;
  const headers = new Headers(options.headers || {});
  if (!headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return { ...options, headers };
}

async function requestJson(path, options = {}) {
  let response;

  try {
    response = await fetch(`${API_ROOT}${path}`, withAuth(options));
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

    const error = new Error(`TimeWise API request failed: ${detail}`);
    error.status = response.status;
    throw error;
  }

  if (data === null) {
    throw new Error("TimeWise API returned an invalid JSON response.");
  }

  return data;
}

function postJson(path, payload) {
  return requestJson(path, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

/**
 * Request ranked learning resources for a weak topic.
 *
 * @param {object} request
 * @param {string} request.topic              Required, 2-200 characters.
 * @param {string} [request.course_id]        Student-owned course UUID.
 * @param {string} [request.task_id]          Student-owned task UUID.
 * @param {number} [request.difficulty]       1-5.
 * @param {string} [request.preferred_format] video | article | practice |
 *                                            course | documentation
 * @param {string} [request.notes]            Up to 500 characters.
 * @returns {Promise<{topic: string, fallback_used: boolean,
 *   recommendations: Array}>}
 */
export function requestRecommendations(request) {
  return postJson("/recommendations", withoutEmptyFields(request));
}

/**
 * Save (or update) feedback for one recommended resource.
 * Repeating the call for the same resource updates the saved entry.
 */
export function saveResourceFeedback({ resourceId, helpful, topic, comment }) {
  return postJson(
    "/feedback",
    withoutEmptyFields({
      resource_id: resourceId,
      helpful,
      topic,
      comment,
    }),
  );
}

/** Load the student's saved feedback (used to restore state on refresh). */
export function listResourceFeedback() {
  return requestJson("/feedback");
}

// The API rejects unknown fields and validates optional ones, so
// leave out blanks instead of sending empty strings or nulls.
function withoutEmptyFields(payload) {
  return Object.fromEntries(
    Object.entries(payload).filter(
      ([, value]) =>
        value !== undefined &&
        value !== null &&
        !(typeof value === "string" && value.trim() === ""),
    ),
  );
}
