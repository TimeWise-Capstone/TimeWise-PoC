import { useEffect, useRef, useState } from "react";
import {
  listCourses,
  saveCourse as persistCourse,
  listAssessments,
  saveAssessment as persistAssessment,
  confirmAssessment,
  deleteAssessment,
  deleteCourse,
} from "../services/planningApi.js";
import "./AcademicIntake.css";

function fromApi(assessment) {
  return {
    id: assessment.id,
    name: assessment.title,
    dueDate: new Date(assessment.due_at).toLocaleDateString("en-CA"),
    weight: Number(assessment.weight_percent),
    effortHours: assessment.estimated_effort_minutes / 60,
    difficulty: assessment.difficulty,
    confirmed: assessment.confirmed,
  };
}

export default function AcademicIntake() {
  const [courses, setCourses] = useState([]);
  const [isLoadingCourses, setIsLoadingCourses] = useState(true);
  const [courseLoadError, setCourseLoadError] = useState("");
  const [reloadCoursesKey, setReloadCoursesKey] = useState(0);
  const [isSavingCourse, setIsSavingCourse] = useState(false);
  const [courseSaveError, setCourseSaveError] = useState("");
  const draftCourseId = useRef(null);

  const [showForm, setShowForm] = useState(false);
  const [showUpload, setShowUpload] = useState(false);
  const [documentFile, setDocumentFile] = useState(null);
  const [documentError, setDocumentError] = useState("");
  const [editingCourse, setEditingCourse] = useState(null);
  const [assessmentCourseId, setAssessmentCourseId] = useState(null);
  const [selectedAssessment, setSelectedAssessment] = useState(null);
  const [editingAssessment, setEditingAssessment] = useState(null);
  const [isSavingAssessment, setIsSavingAssessment] = useState(false);
  const [assessmentError, setAssessmentError] = useState("");
  const [removingCourseId, setRemovingCourseId] = useState(null);
  const [courseRemoveError, setCourseRemoveError] = useState("");
  
  useEffect(() => {
    let active = true;
    setIsLoadingCourses(true);
    setCourseLoadError("");

    listCourses()
            .then(async (savedCourses) => {
        if (!Array.isArray(savedCourses)) {
          throw new Error("TimeWise returned an invalid course list.");
        }
        const withAssessments = await Promise.all(
          savedCourses.map(async (course) => ({
            ...course,
            assessments: (await listAssessments(course.id)).map(fromApi),
          }))
        );
        if (active) {
          setCourses(withAssessments);
        }
      })
      .catch((error) => {
        if (active) {
          setCourseLoadError(error instanceof Error ? error.message : "Could not load courses.");
        }
      })
      .finally(() => {
        if (active) setIsLoadingCourses(false);
      });

    return () => { active = false; };
  }, [reloadCoursesKey]);

  async function saveCourse(event) {
    event.preventDefault();
    if (isSavingCourse) return;

    const data = new FormData(event.currentTarget);
    const name = data.get("name").trim();
    const code = data.get("code").trim();
    const term = data.get("term").trim();
    if (!name || !code || !term) return;

    if (isLoadingCourses || courseLoadError) {
      setCourseSaveError("Courses must load before saving. Return to the overview and retry.");
      return;
    }

    // Reuse the UUID if a save succeeds server-side but its response is lost.
    const courseId = editingCourse?.id ?? draftCourseId.current ?? crypto.randomUUID();
    draftCourseId.current = courseId;
    setCourseSaveError("");
    setIsSavingCourse(true);

    try {
      const saved = await persistCourse(courseId, { name, code, term });
      setCourses((current) =>
        current.some((course) => course.id === saved.id)
          ? current.map((course) =>
              course.id === saved.id ? { ...course, ...saved } : course
            )
          : [...current, { ...saved, assessments: [] }]
      );
      draftCourseId.current = null;
      setEditingCourse(null);
      setShowForm(false);
    } catch (error) {
      // Keep the form and its values visible if the request fails.
      setCourseSaveError(error instanceof Error ? error.message : "Could not save course.");
    } finally {
      setIsSavingCourse(false);
    }
  }

    function putAssessmentInState(courseId, assessment) {
    setCourses((current) =>
      current.map((course) =>
        course.id === courseId
          ? {
              ...course,
              assessments: course.assessments.some((a) => a.id === assessment.id)
                ? course.assessments.map((a) => (a.id === assessment.id ? assessment : a))
                : [...course.assessments, assessment],
            }
          : course
      )
    );
  }

  async function saveAssessment(event) {
    event.preventDefault();
    if (isSavingAssessment) return;

    const data = new FormData(event.currentTarget);
    const name = data.get("name").trim();
    if (!name) return;

    const assessmentId = editingAssessment?.id ?? crypto.randomUUID();
    setAssessmentError("");
    setIsSavingAssessment(true);

    try {
      const saved = await persistAssessment(assessmentCourseId, assessmentId, {
        title: name,
        due_at: new Date(`${data.get("dueDate")}T23:59:00`).toISOString(),
        weight_percent: data.get("weight"),
        estimated_effort_minutes: Math.round(Number(data.get("effortHours")) * 60),
        difficulty: Number(data.get("difficulty")),
      });
      putAssessmentInState(assessmentCourseId, fromApi(saved));
      setAssessmentCourseId(null);
      setEditingAssessment(null);
    } catch (error) {
      setAssessmentError(error instanceof Error ? error.message : "Could not save assessment.");
    } finally {
      setIsSavingAssessment(false);
    }
  }

    async function confirmSelected() {
    setAssessmentError("");
    try {
      const confirmed = await confirmAssessment(selectedAssessment.courseId, selectedAssessment.id);
      putAssessmentInState(selectedAssessment.courseId, fromApi(confirmed));
      setSelectedAssessment({ ...selectedAssessment, confirmed: true });
    } catch (error) {
      setAssessmentError(error instanceof Error ? error.message : "Could not confirm assessment.");
    }
  }

  async function deleteSelected() {
    setAssessmentError("");
    try {
      await deleteAssessment(selectedAssessment.courseId, selectedAssessment.id);
      setCourses((current) =>
        current.map((course) =>
          course.id === selectedAssessment.courseId
            ? { ...course, assessments: course.assessments.filter((a) => a.id !== selectedAssessment.id) }
            : course
        )
      );
      setSelectedAssessment(null);
    } catch (error) {
      setAssessmentError(error instanceof Error ? error.message : "Could not delete assessment.");
    }
  }
  
  async function removeCourse(course) {
    if (removingCourseId) return;

    const drafts = course.assessments.length;
    const message =
      drafts > 0
        ? `Remove ${course.code}? Its ${drafts} draft ${
            drafts === 1 ? "assessment" : "assessments"
          } will also be removed.`
        : `Remove ${course.code}?`;

    if (!window.confirm(message)) return;

    setCourseRemoveError("");
    setRemovingCourseId(course.id);

    try {
      await deleteCourse(course.id);
      setCourses((current) => current.filter((c) => c.id !== course.id));
    } catch (error) {
      setCourseRemoveError(
        error instanceof Error ? error.message : "Could not remove course."
      );
    } finally {
      setRemovingCourseId(null);
    }
  }


  if (showUpload) {
    
  return (
    <section className="ai-page">
      <h1>Upload Academic Document</h1>
      <p className="subtext">
        Select a course syllabus PDF to begin academic intake.
      </p>

      <div className="panel ai-form">
        <label>
          Select a PDF Document
          <input
            type="file"
            accept=".pdf,application/pdf"
            aria-describedby="document-status"
            onChange={(event) => {
              const file = event.target.files[0];

              setDocumentFile(null);
              setDocumentError("");

              if (!file) return;

              if (!file.name.toLowerCase().endsWith(".pdf")) {
                setDocumentError("Please select a PDF document.");
                event.target.value = "";
                return;
              }

              if (file.size === 0 || file.size > 10 * 1024 * 1024) {
                setDocumentError(
                  "Select a non-empty PDF no larger than 10 MB."
                );
                event.target.value = "";
                return;
              }

              setDocumentFile(file);
            }}
          />
        </label>

        <div id="document-status" aria-live="polite">
          {documentError && <p role="alert">{documentError}</p>}

          <p>
            {documentFile
              ? `Selected: ${documentFile.name}`
              : "Ready to select a document. Maximum size: 10 MB."}
          </p>
        </div>

        <p className="muted">
          UI prototype: files are selected locally. Uploading and
          automatic extraction are not connected.
        </p>

        <div className="btn-row">
          <button
            className="btn"
            type="button"
            onClick={() => {
              setShowUpload(false);
              setDocumentFile(null);
              setDocumentError("");
            }}
          >
            Return to Overview
          </button>
          <button
  className="btn primary"
  type="button"
  disabled={!documentFile}
  onClick={() => {
    setEditingCourse({
      name: "Sample Programming Course",
      code: "PROG 3001",
      term: "Fall 2026",
    });

    setDocumentFile(null);
    setDocumentError("");
    setShowUpload(false);
    setShowForm(true);
  }}
>
  Preview Sample Import
</button>
        </div>
      </div>
    </section>
  );
}
  if (selectedAssessment !== null) {
    return (
      <section className="ai-page">
        <h1>Assessment Details</h1>
        <p className="subtext">
          Review the assessment information.
        </p>

        <div className="panel">
          <div className="ai-assessment-header">
            <h2>{selectedAssessment.name}</h2>

            {!selectedAssessment.confirmed && (
              <button
                className="btn"
                type="button"
                onClick={() => {
                  setEditingAssessment(selectedAssessment);
                  setAssessmentCourseId(selectedAssessment.courseId);
                  setSelectedAssessment(null);
                }}
              >
                Edit Assessment
              </button>
            )}
          </div>

          <dl className="ai-details">
            <div>
              <dt>Course</dt>
              <dd>{selectedAssessment.courseCode}</dd>
            </div>

            <div>
              <dt>Status</dt>
              <dd>{selectedAssessment.confirmed ? "Confirmed" : "Draft"}</dd>
            </div>

            <div>
              <dt>Due Date</dt>
              <dd>{selectedAssessment.dueDate}</dd>
            </div>

                    <div>
              <dt>Grade Weight</dt>
              <dd>{selectedAssessment.weight}%</dd>
            </div>

            <div>
              <dt>Estimated Effort</dt>
              <dd>{selectedAssessment.effortHours} hours</dd>
            </div>

            <div>
              <dt>Difficulty</dt>
              <dd>{selectedAssessment.difficulty} / 5</dd>
            </div>
          </dl>

          {assessmentError && <p role="alert" className="muted">{assessmentError}</p>}
        </div>

              <div className="btn-row">
          <button
            className="btn"
            type="button"
            onClick={() => {
              setAssessmentError("");
              setSelectedAssessment(null);
            }}
          >
            Back to Courses
          </button>

          {!selectedAssessment.confirmed && (
            <>
              <button className="btn" type="button" onClick={deleteSelected}>
                Delete
              </button>
              <button className="btn primary" type="button" onClick={confirmSelected}>
                Confirm for Planning
              </button>
            </>
          )}
        </div>
      </section>
    );
  }

  if (assessmentCourseId !== null) {
    const course = courses.find(
      (course) => course.id === assessmentCourseId
    );

    return (
      <section className="ai-page">
        <h1>
          {editingAssessment ? "Edit Assessment" : "Add Assessment"}
        </h1>
        <p className="subtext">
          Enter assessment information for {course.code}.
        </p>

        <form className="panel ai-form" onSubmit={saveAssessment}>
          <label>
            Assessment Name
            <input
              name="name"
              defaultValue={editingAssessment?.name ?? ""}
              required
              pattern=".*\S.*"
            />
          </label>

          <label>
            Due Date
            <input
              name="dueDate"
              type="date"
              defaultValue={editingAssessment?.dueDate ?? ""}
              required
            />
          </label>

                    <label>
            Grade Weight (%)
            <input
              name="weight"
              type="number"
              min="0"
              max="100"
              step="0.1"
              defaultValue={editingAssessment?.weight ?? ""}
              required
            />
          </label>

                    <label>
            Estimated Effort (hours)
            <input
              name="effortHours"
              type="number"
              min="0.25"
              step="0.25"
              defaultValue={editingAssessment?.effortHours ?? ""}
              required
            />
          </label>

          <label>
            Difficulty (1-5)
            <select
              name="difficulty"
              defaultValue={editingAssessment?.difficulty ?? 3}
            >
              <option value="1">1 - Easy</option>
              <option value="2">2</option>
              <option value="3">3</option>
              <option value="4">4</option>
              <option value="5">5 - Hard</option>
            </select>
          </label>

          {assessmentError && <p role="alert" className="muted">{assessmentError}</p>}

          <div className="btn-row">
            <button
              className="btn"
              type="button"
                            onClick={() => {
                setAssessmentError("");
                setAssessmentCourseId(null);
                setEditingAssessment(null);
              }}
            >
              Cancel
            </button>

            <button className="btn primary" type="submit" disabled={isSavingAssessment}>
              {isSavingAssessment ? "Saving..." : "Save Assessment"}
            </button>
          </div>
        </form>
      </section>
    );
  }

  if (showForm) {
    return (
      <section className="ai-page">
        <h1>
  {editingCourse?.id != null
    ? "Edit Course"
    : editingCourse
      ? "Review Sample Import"
      : "Add Course"}
</h1>

{editingCourse && editingCourse.id == null && (
  <p className="muted">
    These are sample values, not information extracted from your PDF.
    Review and change them before saving.
  </p>
)}
        <p className="subtext">Enter your course information.</p>

        {courseSaveError && <p role="alert" className="muted">{courseSaveError}</p>}

        <form className="panel ai-form" onSubmit={saveCourse}>
          <label>
            Course Name
            <input
              name="name"
              maxLength={200}
              defaultValue={editingCourse?.name ?? ""}
              required
              pattern=".*\S.*"
            />
          </label>

          <label>
            Course Code
            <input
              name="code"
              maxLength={32}
              defaultValue={editingCourse?.code ?? ""}
              required
              pattern=".*\S.*"
            />
          </label>

          <label>
            Academic Term
            <input
              name="term"
              maxLength={40}
              defaultValue={editingCourse?.term ?? ""}
              placeholder="Fall 2026"
              required
              pattern=".*\S.*"
            />
          </label>

          <div className="btn-row">
            <button
              className="btn"
              type="button"
              disabled={isSavingCourse}
              onClick={() => {
                draftCourseId.current = null;
                setCourseSaveError("");
                setShowForm(false);
                setEditingCourse(null);
              }}
            >
              Cancel
            </button>

            <button className="btn primary" type="submit" disabled={isSavingCourse}>
              {isSavingCourse ? "Saving..." : "Save Course"}
            </button>
          </div>
        </form>
      </section>
    );
  }

  return (
    <section className="ai-page">
      <h1>Courses & Assessments</h1>
      <p className="subtext">
        Manage your courses and assessment information.
      </p>

      <div className="btn-row">
        <button
          className="btn primary"
          type="button"
          disabled={isLoadingCourses || Boolean(courseLoadError)}
          onClick={() => {
            draftCourseId.current = null;
            setCourseSaveError("");
            setEditingCourse(null);
            setShowForm(true);
          }}
        >
          Add Course
        </button>
        <button
  className="btn"
  type="button"
  onClick={() => setShowUpload(true)}
>
  Upload Document
</button>
      </div>

      <h2 className="section-title">My Courses</h2>

      {isLoadingCourses && <p role="status" className="muted">Loading saved courses...</p>}
      {courseLoadError && (
        <div className="panel" role="alert">
          <p>Could not load courses: {courseLoadError}</p>
          <button className="btn" type="button" onClick={() => setReloadCoursesKey((key) => key + 1)}>
            Retry Loading
          </button>
        </div>
      )}
      {courseRemoveError && (
        <p role="alert" className="muted">{courseRemoveError}</p>
      )}
      {!isLoadingCourses && !courseLoadError && courses.length === 0 && (
        <p className="muted">No courses saved yet. Select Add Course to get started.</p>
      )}
      {!isLoadingCourses && !courseLoadError && courses.length > 0 && (
                <p className="muted">Confirm an assessment to send it to your study plan.</p>
      )}

      <div className="ai-course-list">
        {courses.map((course) => (
          <article className="panel" key={course.id}>
            <div className="ai-assessment-header">
              <h2>
                {course.code} — {course.name}
              </h2>

              <div className="ai-course-actions">
                <button
                  className="btn"
                  type="button"
                  onClick={() => {
                    draftCourseId.current = null;
                    setCourseSaveError("");
                    setEditingCourse(course);
                    setShowForm(true);
                  }}
                >
                  Edit Course
                </button>

                {!course.assessments.some((a) => a.confirmed) && (
                  <button
                    className="btn"
                    type="button"
                    disabled={removingCourseId === course.id}
                    onClick={() => removeCourse(course)}
                  >
                    {removingCourseId === course.id ? "Removing..." : "Remove Course"}
                  </button>
                )}
              </div>
            </div>


            <p className="muted">{course.term}</p>
            <p>
              {course.assessments.length}{" "}
              {course.assessments.length === 1
                ? "assessment"
                : "assessments"}
            </p>

            {course.assessments.map((assessment) => (
              <div className="ai-assessment" key={assessment.id}>
                <div className="ai-assessment-header">
                  <strong>{assessment.name}</strong>

                  <button
                    className="btn"
                    type="button"
                    onClick={() =>
                      setSelectedAssessment({
                        ...assessment,
                        courseId: course.id,
                        courseCode: course.code,
                      })
                    }
                  >
                    View Details
                  </button>
                </div>

                <p className="muted">
                                    {assessment.confirmed ? "Confirmed" : "Draft"} · Due {assessment.dueDate} · Weight{" "}
                  {assessment.weight}%
                </p>
              </div>
            ))}

            <button
              className="btn"
              type="button"
              onClick={() => {
                setEditingAssessment(null);
                setAssessmentCourseId(course.id);
              }}
            >
              Add Assessment
            </button>
          </article>
        ))}
      </div>
    </section>
  );
}