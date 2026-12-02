import { useState } from "react";
import { extractSyllabus, saveAssessment, saveCourse } from "../services/planningApi.js";
import { dateForWeek } from "../services/weekDates.js";

const NEW_COURSE = "new";

const sameCode = (a, b) =>
  (a ?? "").replace(/\s+/g, "").toUpperCase() === (b ?? "").replace(/\s+/g, "").toUpperCase();

export default function SyllabusImport({ courses, onCourseSaved, onSaved, onClose }) {
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [detected, setDetected] = useState(null);
  const [courseChoice, setCourseChoice] = useState(NEW_COURSE);
  const [newCourse, setNewCourse] = useState({ name: "", code: "", term: "" });
  const [newCourseId] = useState(() => crypto.randomUUID());
  const [termStart, setTermStart] = useState("");
  const [rows, setRows] = useState(null);

  function chooseFile(event) {
    const selected = event.target.files[0];
    setFile(null);
    setMessage("");
    if (!selected) return;
    if (!selected.name.toLowerCase().endsWith(".pdf")) {
      setMessage("Please select a PDF document.");
    } else if (selected.size === 0 || selected.size > 10 * 1024 * 1024) {
      setMessage("Select a non-empty PDF no larger than 10 MB.");
    } else {
      setFile(selected);
    }
  }

  async function extract() {
    setBusy(true);
    setMessage("");
    try {
      const result = await extractSyllabus(file);
      const match = courses.find((c) => result.course.code && sameCode(c.code, result.course.code));
      setDetected(result.course);
      setNewCourse({
        name: result.course.name ?? "",
        code: result.course.code ?? "",
        term: result.course.term ?? "",
      });
      setCourseChoice(match?.id ?? NEW_COURSE);
      setRows(
        result.candidates.map((c, key) => ({
          key,
          include: true,
          title: c.title,
          dueDate: c.due_date ?? "",
          week: c.due_week,
          fromWeek: false,
          weight: c.weight_percent,
          effortHours: 2,
          difficulty: 3,
          issues: c.issues,
        }))
      );
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  function updateRow(key, changes) {
    setRows((current) => current.map((row) => (row.key === key ? { ...row, ...changes } : row)));
  }

  function changeTermStart(value) {
    setTermStart(value);
    setRows((current) =>
      current.map((row) =>
        row.week && (!row.dueDate || row.fromWeek)
          ? { ...row, dueDate: dateForWeek(value, row.week), fromWeek: true }
          : row
      )
    );
  }

  async function save() {
    const selected = rows.filter((row) => row.include);
    if (courseChoice === NEW_COURSE && !(newCourse.name.trim() && newCourse.code.trim() && newCourse.term.trim())) {
      setMessage("Course name, code and term are required.");
      return;
    }
    const missing = selected.find((row) => !row.title.trim() || !row.dueDate || row.weight === "");
    if (missing) {
      setMessage(`"${missing.title || "Untitled"}" needs a name, due date and weight.`);
      return;
    }

    setBusy(true);
    setMessage("");
    try {
      let courseId = courseChoice;
      if (courseChoice === NEW_COURSE) {
        const course = await saveCourse(newCourseId, {
          name: newCourse.name.trim(),
          code: newCourse.code.trim(),
          term: newCourse.term.trim(),
        });
        onCourseSaved(course);
        courseId = course.id;
        setCourseChoice(course.id);
      }
      for (const row of selected) {
        const saved = await saveAssessment(courseId, crypto.randomUUID(), {
          title: row.title.trim(),
          due_at: new Date(`${row.dueDate}T23:59:00`).toISOString(),
          weight_percent: String(row.weight),
          estimated_effort_minutes: Math.round(Number(row.effortHours) * 60),
          difficulty: Number(row.difficulty),
        });
        onSaved(courseId, saved);
        updateRow(row.key, { include: false, saved: true });
      }
      onClose();
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  if (rows === null) {
    return (
      <section className="ai-page">
        <h1>Upload Course Outline</h1>
        <p className="subtext">
          Upload a course outline or course plan PDF. TimeWise suggests the course and
          its graded assessments for you to review.
        </p>
        <div className="panel ai-form">
          <label>
            Select a PDF Document
            <input type="file" accept=".pdf,application/pdf" onChange={chooseFile} />
          </label>
          <p>{file ? `Selected: ${file.name}` : "Maximum size: 10 MB. Text-based PDFs only."}</p>
          {message && <p role="alert">{message}</p>}
          <div className="btn-row">
            <button className="btn" type="button" onClick={onClose}>
              Return to Overview
            </button>
            <button className="btn primary" type="button" disabled={!file || busy} onClick={extract}>
              {busy ? "Reading PDF..." : "Extract Course Outline"}
            </button>
          </div>
        </div>
      </section>
    );
  }

  const selectedCount = rows.filter((row) => row.include).length;

  return (
    <section className="ai-page">
      <h1>Review Extracted Course Outline</h1>
      <p className="subtext">
        Check every value. Assessments are saved as <strong>drafts</strong>; confirm them
        later to add them to your study plan.
      </p>

      <div className="panel ai-form">
        <h2>Course</h2>
        <p className="muted">
          Found in the PDF:{" "}
          {[detected.code, detected.name, detected.term].filter(Boolean).join(" · ") || "nothing"}
        </p>
        <label>
          Add assessments to
          <select value={courseChoice} onChange={(e) => setCourseChoice(e.target.value)}>
            <option value={NEW_COURSE}>New course</option>
            {courses.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} — {c.name}
              </option>
            ))}
          </select>
        </label>
        {courseChoice === NEW_COURSE &&
          [
            ["name", "Course Name"],
            ["code", "Course Code"],
            ["term", "Academic Term"],
          ].map(([field, label]) => (
            <label key={field}>
              {label}
              <input
                value={newCourse[field]}
                onChange={(e) => setNewCourse({ ...newCourse, [field]: e.target.value })}
              />
            </label>
          ))}
      </div>

      {rows.some((row) => row.week) && (
        <div className="panel ai-form">
          <label>
            Term Start Date (first day of Week 1)
            <input type="date" value={termStart} onChange={(e) => changeTermStart(e.target.value)} />
          </label>
        </div>
      )}

      <h2 className="section-title">Assessments</h2>
      {rows.length === 0 && <p className="muted">No assessments were found. Add them manually.</p>}

      <div className="ai-course-list">
        {rows
          .filter((row) => !row.saved)
          .map((row) => (
            <article className="panel ai-form" key={row.key}>
              <label className="ai-import-include">
                <input
                  type="checkbox"
                  checked={row.include}
                  onChange={(e) => updateRow(row.key, { include: e.target.checked })}
                />
                Import this assessment
              </label>
              {!row.dueDate && row.issues.map((issue) => (
                <p className="muted" key={issue}>Check: {issue}.</p>
              ))}
              {row.fromWeek && <p className="muted">Date set from week {row.week}.</p>}
              <label>
                Assessment Name
                <input value={row.title} onChange={(e) => updateRow(row.key, { title: e.target.value })} />
              </label>
              <label>
                Due Date
                <input
                  type="date"
                  value={row.dueDate}
                  onChange={(e) => updateRow(row.key, { dueDate: e.target.value, fromWeek: false })}
                />
              </label>
              <label>
                Grade Weight (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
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
                <select value={row.difficulty} onChange={(e) => updateRow(row.key, { difficulty: e.target.value })}>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>{n}</option>
                  ))}
                </select>
              </label>
            </article>
          ))}
      </div>

      {message && <p role="alert">{message}</p>}

      <div className="btn-row">
        <button className="btn" type="button" disabled={busy} onClick={onClose}>
          Cancel
        </button>
        <button className="btn primary" type="button" disabled={busy} onClick={save}>
          {busy ? "Saving..." : `Save ${selectedCount} as Drafts`}
        </button>
      </div>
    </section>
  );
}