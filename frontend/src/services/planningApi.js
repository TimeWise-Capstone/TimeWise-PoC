/**
 * TimeWise — Planning API Client
 * M6.2A: Frontend/backend communication foundation
 *
 * Uses same-origin /api requests during development.
 * The Vite development server proxies these to FastAPI.
 */

import { getAccessToken } from "./authClient.js";

const API_ROOT = "/api/v1";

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


/**
 * M8 — Persistent academic planning API.
 *
 * Authentication is configured separately for the local
 * development environment. Do not embed a bearer token here.
 */

function putJson(path, payload) {
  return requestJson(path, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

// Persistent academic courses

export function listCourses() {
  return requestJson("/courses");
}

export function saveCourse(courseId, course) {
  return putJson(`/courses/${encodeURIComponent(courseId)}`, course);
}

export function extractSyllabus(file) {
  return requestJson("/syllabus/extract", {
    method: "POST",
    headers: { "Content-Type": "application/pdf" },
    body: file,
  });
}

export async function deleteCourse(courseId) {
  let response;

  try {
    response = await fetch(
      `${API_ROOT}/courses/${encodeURIComponent(courseId)}`,
      withAuth({ method: "DELETE" }),
    );
  } catch {
    throw new Error(
      "Cannot reach the TimeWise API. Check that FastAPI is running.",
    );
  }

  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : `HTTP ${response.status}`;

    const error = new Error(`Could not remove course: ${detail}`);
    error.status = response.status;
    throw error;
  }
}
// Persistent academic tasks

export function listAcademicTasks() {
  return requestJson("/scheduling-inputs/tasks");
}

export function saveAcademicTask(taskId, task) {
  return putJson(
    `/scheduling-inputs/tasks/${encodeURIComponent(taskId)}`,
    task,
  );
}

// Persistent study availability

export function listStudyAvailability() {
  return requestJson("/scheduling-inputs/availability");
}

export function saveStudyAvailability(windowId, availability) {
  return putJson(
    `/scheduling-inputs/availability/${encodeURIComponent(windowId)}`,
    availability,
  );
}

// Persistent student commitments

export function listStudentCommitments() {
  return requestJson("/scheduling-inputs/commitments");
}

export function saveStudentCommitment(commitmentId, commitment) {
  return putJson(
    `/scheduling-inputs/commitments/${encodeURIComponent(commitmentId)}`,
    commitment,
  );
}

// Persistent study plans

export function generatePersistentStudyPlan(planId, request) {
  return putJson(
    `/planning/plans/${encodeURIComponent(planId)}`,
    request,
  );
}

export function getPersistentStudyPlan(planId) {
  return requestJson(
    `/planning/plans/${encodeURIComponent(planId)}`,
  );
}

export function getLatestPersistentStudyPlan() {
  return requestJson("/planning/plans/latest");
}

// FA2 historical study-plan revision discovery.
// Requests use the existing same-origin API/proxy and authentication setup.
export function listStudyPlanRevisions(planId) {
  return requestJson(
    `/planning/plans/${encodeURIComponent(planId)}/revisions`,
  );
}

export function getHistoricalStudyPlanRevision(revisionId) {
  return requestJson(
    `/planning/revisions/${encodeURIComponent(revisionId)}`,
  );
}

// FA2 historical study-session progress reporting.
// Student identity is supplied by authentication, not by the client.
export function listStudySessionReports(revisionId) {
  return requestJson(
    `/planning/revisions/${encodeURIComponent(revisionId)}/reports`,
  );
}

export function getStudySessionReport(revisionId, blockId) {
  return requestJson(
    `/planning/revisions/${encodeURIComponent(revisionId)}/blocks/${encodeURIComponent(blockId)}/report`,
  );
}

export function submitStudySessionReport(revisionId, blockId, report) {
  return putJson(
    `/planning/revisions/${encodeURIComponent(revisionId)}/blocks/${encodeURIComponent(blockId)}/report`,
    report,
  );
}

// FA2 read-only recovery proposal calculation.
// POST requests a calculation; this endpoint does not save a plan.
export function previewHistoricalStudyPlanRecovery(revisionId, settings) {
  return requestJson(
    `/planning/revisions/${encodeURIComponent(revisionId)}/recovery/preview`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(settings),
    },
  );
}

// Explicit FA2 recovery acceptance.
export function acceptHistoricalStudyPlanRecovery(
  revisionId,
  proposalToken,
) {
  return requestJson(
    `/planning/revisions/${encodeURIComponent(revisionId)}/recovery/accept`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        proposal_token: proposalToken,
        confirmed: true,
      }),
    },
  );
}

// FA1 assessments

export function listAssessments(courseId) {
  return requestJson(`/courses/${encodeURIComponent(courseId)}/assessments`);
}

export function saveAssessment(courseId, assessmentId, assessment) {
  return putJson(
    `/courses/${encodeURIComponent(courseId)}/assessments/${encodeURIComponent(assessmentId)}`,
    assessment,
  );
}

export function confirmAssessment(courseId, assessmentId) {
  return requestJson(
    `/courses/${encodeURIComponent(courseId)}/assessments/${encodeURIComponent(assessmentId)}/confirm`,
    { method: "POST" },
  );
}

export async function deleteAssessment(courseId, assessmentId) {
  const response = await fetch(
    `/api/v1/courses/${encodeURIComponent(courseId)}/assessments/${encodeURIComponent(assessmentId)}`,
    withAuth({ method: "DELETE" }),
  );

  if (!response.ok) {
    throw new Error(`Could not delete assessment (HTTP ${response.status}).`);
  }
}
