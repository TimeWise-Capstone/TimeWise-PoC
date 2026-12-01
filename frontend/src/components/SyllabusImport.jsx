import { useState } from "react";
import { extractSyllabus, saveAssessment } from "../services/planningApi.js";

const MAX_PDF_BYTES = 10 * 1024 * 1024;
const DEFAULT_EFFORT_HOURS = 2;
const DEFAULT_DIFFICULTY = 3;

function toRow(candidate, index, existingTitles) {
  const duplicate = existingTitles.has(candidate.title.trim().toLowerCase());
  return {
    key: index,
    include: !duplicate,
    duplicate,
    title: candidate.title,
    dueDate: candidate.due_date ?? "",
    weight: candidate.weight_percent ?? "",
    effortHours: DEFAULT_EFFORT_HOURS,
    difficulty: DEFAULT_DIFFICULTY,
    issues: candidate.issues ?? [],
  };
}

function rowProblem(row) {
  if (!row.title.trim()) return "Name is required.";
  if (!row.dueDate) return "Due date is required.";
  const weight = Number(row.weight);
  if (row.weight === "" || Number.isNaN(weight) || weight < 0 || weight > 100) {
    return "Weight must be between 0 and 100.";
  }
  if (!(Number(row.effortHours) > 0)) return "Effort must be more than 0 hours.";
  return "";
}

export default function SyllabusImport({ courses, onSaved, onClose }) {
  const [courseId, setCourseId] = useState(courses[0]?.id ?? "");
  const [file, setFile] = useState(null);
  const [fileError, setFileError] = useState("");
  const [isExtracting, setIsExtracting] = useState(false);
  const [rows, setRows] = useState(null);
  const [isSaving, setIsSaving] = useState(false);
  const [message, setMessage] = useState("");

  const course = courses.find((c) => c.id === courseId);

  function chooseFile(event) {
    const selected = event.target.files[0];
    setFile(null);
    setFileError("");
    if (!selected) return;

    if (!selected.name.toLowerCase().endsWith(".pdf")) {
      setFileError("Please select a PDF document.");
      event.target.value = "";
      return;
    }
    if (selected.size === 0 || selected.size > MAX_PDF_BYTES) {
      setFileError("Select a non-empty PDF no larger than 10 MB.");
      event.target.value = "";
      return;
    }
    setFile(selected);
  }

  async function extract() {
    if (!file || !course || isExtracting) return;
    setMessage("");
    setIsExtracting(true);

    try {
      const result = await extractSyllabus(course.id, file);
      const existing = new Set(
        course.assessments.map((a) => a.name.trim().toLowerCase())
      );
      setRows(result.candidates.map((c, i) => toRow(c, i, existing)));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not read the PDF.");
    } finally {
      setIsExtracting(false);
    }
  }

  function updateRow(key, changes) {
    setRows((current) =>
      current.map((row) => (row.key === key ? { ...row, ...changes } : row))
    );
  }

  async function saveSelected() {
    if (isSaving) return;
    const selected = rows.filter((row) => row.include);

    const invalid = selected.find((row) => rowProblem(row));
    if (invalid) {
      setMessage(`"${invalid.title || "Untitled"}": ${rowProblem(invalid)}`);
      return;
    }

    setMessage("");
    setIsSaving(true);
    const savedKeys = [];

    try {
      for (const row of selected) {
        const saved = await saveAssessment(course.id, crypto.randomUUID(), {
          title: row.title.trim(),
          due_at: new Date(`${row.dueDate}T23:59:00`).toISOString(),
          weight_percent: String(row.weight),
          estimated_effort_minutes: Math.round(Number(row.effortHours) * 60),
          difficulty: Number(row.difficulty),
        });
        onSaved(course.id, saved);
        savedKeys.push(row.key);
      }
      onClose();
    } catch (error) {
      // keep the rows that did not save so the student can fix and retry
      setRows((current) => current.filter((row) => !savedKeys.includes(row.key)));
      setMessage(
        `${savedKeys.length} saved. ` +
          (error instanceof Error ? error.message : "Could not save assessment.")
      );
    } finally {
      setIsSaving(false);
    }
  }

  if (rows !== null) {
    const selectedCount = rows.filter((row) => row.include).length;

    return (
      <section className="ai-page">
        <h1>Review Extracted Assessments</h1>
        <p className="subtext">
          Check every value for {course.code}. Effort and difficulty are not in
          the syllabus, so the defaults need your review. Selected rows are saved
          as <strong>drafts</strong>; confirm them later to add them to your study plan.
        </p>

        {rows.length === 0 && (
          <div className="panel">
            <p>No assessments with a grade weight were found in this PDF.</p>
            <p className="muted">You can still add assessments manually.</p>
          </div>
        )}

        <div className="ai-course-list">
          {rows.map((row) => (
            <article className="panel ai-form ai-import-row" key={row.key}>
              <label className="ai-import-include">
                <input
                  type="checkbox"
                  checked={row.include}
                  onChange={(e) => updateRow(row.key, { include: e.target.checked })}
                />
                Import this assessment
              </label>

              {row.duplicate && (
                <p className="muted">Already exists in this course; not selected by default.</p>
              )}
              {row.issues.map((issue) => (
                <p className="muted" key={issue}>Check: {issue}.</p>
              ))}

              <label>
                Assessment Name
                <input
                  value={row.title}
                  maxLength={200}
                  onChange={(e) => updateRow(row.key, { title: e.target.value })}
                />
              </label>

              <label>
                Due Date
                <input
                  type="date"
                  value={row.dueDate}
                  onChange={(e) => updateRow(row.key, { dueDate: e.target.value })}
                />
              </label>

              <label>
                Grade Weight (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.1"
                  value={row.weight}
                  onChange={(e) => updateRow(row.key, { weight: e.target.value })}
                />
              </label>

              <label>
                Estimated Effort (hours)
                <input
                  type="number"
                  min="0.25"
                  step="0.25"
                  value={row.effortHours}
                  onChange={(e) => updateRow(row.key, { effortHours: e.target.value })}
                />
              </label>

              <label>
                Difficulty (1-5)
                <select
                  value={row.difficulty}
                  onChange={(e) => updateRow(row.key, { difficulty: e.target.value })}
                >
                  <option value="1">1 - Easy</option>
                  <option value="2">2</option>
                  <option value="3">3</option>
                  <option value="4">4</option>
                  <option value="5">5 - Hard</option>
                </select>
              </label>
            </article>
          ))}
        </div>

        {message && <p role="alert" className="muted">{message}</p>}

        <div className="btn-row">
          <button className="btn" type="button" disabled={isSaving} onClick={onClose}>
            Cancel
          </button>
          <button
            className="btn primary"
            type="button"
            disabled={isSaving || selectedCount === 0}
            onClick={saveSelected}
          >
            {isSaving ? "Saving..." : `Save ${selectedCount} as Drafts`}
          </button>
        </div>
      </section>
    );
  }

  return (
    <section className="ai-page">
      <h1>Upload Academic Document</h1>
      <p className="subtext">
        Upload a course syllabus PDF and TimeWise will suggest its graded
        assessments for you to review.
      </p>

      <div className="panel ai-form">
        {courses.length === 0 ? (
          <p>Add a course first, then upload its syllabus.</p>
        ) : (
          <label>
            Course
            <select value={courseId} onChange={(e) => setCourseId(e.target.value)}>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} — {c.name}
                </option>
              ))}
            </select>
          </label>
        )}

        <label>
          Select a PDF Document
          <input
            type="file"
            accept=".pdf,application/pdf"
            aria-describedby="document-status"
            onChange={chooseFile}
          />
        </label>

        <div id="document-status" aria-live="polite">
          {fileError && <p role="alert">{fileError}</p>}
          <p>
            {file ? `Selected: ${file.name}` : "Maximum size: 10 MB. Text-based PDFs only."}
          </p>
        </div>

        {message && <p role="alert" className="muted">{message}</p>}

        <div className="btn-row">
          <button className="btn" type="button" onClick={onClose}>
            Return to Overview
          </button>
          <button
            className="btn primary"
            type="button"
            disabled={!file || !course || isExtracting}
            onClick={extract}
          >
            {isExtracting ? "Reading PDF..." : "Extract Assessments"}
          </button>
        </div>
      </div>
    </section>
  );
}