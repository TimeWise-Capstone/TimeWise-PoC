import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import './ResourceRequest.css';
import { listAcademicTasks, listCourses } from '../services/planningApi';
import {
  listResourceFeedback,
  requestRecommendations,
  saveResourceFeedback,
} from '../services/resourceApi';

// FA4 — Request Learning Resources.
// Courses, tasks, recommendations and feedback come from the TimeWise API.
// Ranking is transparent keyword matching (KeywordRankingStrategy), not ML.

const NO_TASK = '';

// "How much does this block you?" maps to the resource difficulty the
// student is ready for: the more stuck, the gentler the resources.
const LEVELS = [
  { label: 'Somewhat unsure', difficulty: 3 },
  { label: 'Struggling', difficulty: 2 },
  { label: 'Completely stuck', difficulty: 1 },
];

const FORMATS = [
  { label: 'Video', value: 'video' },
  { label: 'Article', value: 'article' },
  { label: 'Practice problems', value: 'practice' },
  { label: 'Any', value: null },
];

const FORMAT_LABELS = {
  video: 'Video',
  article: 'Article',
  practice: 'Practice problems',
  course: 'Course',
  documentation: 'Documentation',
};

const HELPFUL_REASONS = ['Clear explanation', 'Right difficulty', 'Good length', 'Good examples'];
const NOT_HELPFUL_REASONS = ['Too advanced', 'Too basic', 'Wrong topic', 'Too long', 'Hard to follow'];

function courseLabel(course) {
  return `${course.code} · ${course.name}`;
}

function matchLabel(item, index) {
  if (item.is_fallback) return 'General';
  if (index === 0) return 'Best match';
  if (index <= 2) return 'Strong match';
  return 'Good match';
}

function resourceMeta(resource) {
  return `${FORMAT_LABELS[resource.format] ?? resource.format} · Level ${resource.difficulty} of 5 · Provider: ${resource.provider}`;
}

// Join backend reasons into one sentence list, ending with exactly one period.
function formatReasons(reasons) {
  return reasons.map((r) => (/[.!?]$/.test(r) ? r : `${r}.`)).join(' ');
}

function feedbackLabel(saved) {
  if (!saved) return 'Give Feedback';
  return saved.helpful ? 'Marked helpful' : 'Marked not helpful';
}

function Chips({ options, value, onChange }) {
  return (
    <div className="res-chips">
      {options.map((o) => (
        <button
          type="button"
          key={o}
          className={value === o ? 'res-chip selected' : 'res-chip'}
          onClick={() => onChange(o)}
        >
          {o}
        </button>
      ))}
    </div>
  );
}

function RequestScreen({ request, setRequest, courses, tasks, loadError, submitting, submitError, onSubmit }) {
  const [showError, setShowError] = useState(false);
  const set = (key) => (value) => setRequest({ ...request, [key]: value });
  const topicTooShort = request.topic.trim().length < 2;
  const invalid = showError && topicTooShort;
  const courseTasks = tasks.filter((t) => t.course_id === request.courseId);

  const submit = (e) => {
    e.preventDefault();
    if (topicTooShort) {
      setShowError(true);
      return;
    }
    onSubmit();
  };

  return (
    <>
      <div className="res-head">
        <div>
          <h1>Get Help With a Difficult Topic</h1>
          <div className="subtext">
            Tell TimeWise what you are struggling with and it will recommend learning resources that
            fit your course and the way you like to learn.
          </div>
        </div>
        <Link className="btn" to="/">Back to Dashboard</Link>
      </div>

      <section className="res-grid">
        <form className="panel" onSubmit={submit} noValidate>
          <h2>Request Resources</h2>
          <p className="res-panel-sub">
            Choose a course and describe the topic or task. Nothing is changed in your study plan.
          </p>

          {loadError && <div className="res-error" role="alert">{loadError}</div>}

          <div className="res-two">
            <div className="res-field">
              <label htmlFor="res-course">Course (optional)</label>
              <select id="res-course" className="res-select" value={request.courseId}
                onChange={(e) => setRequest({ ...request, courseId: e.target.value, taskId: NO_TASK })}>
                <option value="">Any course</option>
                {courses.map((c) => <option key={c.id} value={c.id}>{courseLabel(c)}</option>)}
              </select>
              {courses.length === 0 && !loadError && (
                <div className="res-help">No saved courses yet. Add one in Academic Intake.</div>
              )}
            </div>
            <div className="res-field">
              <label htmlFor="res-task">Related task (optional)</label>
              <select id="res-task" className="res-select" value={request.taskId}
                disabled={!request.courseId}
                onChange={(e) => set('taskId')(e.target.value)}>
                <option value={NO_TASK}>None</option>
                {courseTasks.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
              </select>
            </div>
          </div>

          <div className="res-field">
            <label htmlFor="res-topic">Topic you are struggling with</label>
            <input id="res-topic" className={invalid ? 'res-input invalid' : 'res-input'}
              value={request.topic} onChange={(e) => set('topic')(e.target.value)}
              maxLength={200}
              placeholder="For example: SQL joins" />
            {invalid
              ? <div className="res-error">Enter a topic so TimeWise knows what to look for.</div>
              : <div className="res-help">Required. Type your own topic.</div>}
          </div>

          <div className="res-field">
            <span className="res-label">How much does this topic block you?</span>
            <Chips options={LEVELS.map((l) => l.label)} value={request.level} onChange={set('level')} />
          </div>

          <div className="res-field">
            <span className="res-label">Preferred format (optional)</span>
            <Chips options={FORMATS.map((f) => f.label)} value={request.format} onChange={set('format')} />
          </div>

          <div className="res-field">
            <label htmlFor="res-notes">Anything else TimeWise should know? (optional)</label>
            <textarea id="res-notes" className="res-textarea" value={request.notes}
              maxLength={500}
              onChange={(e) => set('notes')(e.target.value)}
              placeholder="For example: I understand inner joins but get lost on outer joins." />
          </div>

          {submitError && <div className="res-error" role="alert">{submitError}</div>}

          <div className="btn-row">
            <button type="submit" className="btn primary" disabled={submitting}>
              {submitting ? 'Finding Resources...' : 'Find Resources'}
            </button>
            <Link className="btn" to="/">Cancel</Link>
          </div>
        </form>

        <div className="panel">
          <h2>What happens next</h2>
          <p className="res-panel-sub">Your request is used only to find relevant resources for you.</p>
          <div className="res-card">
            <div className="res-card-title">1. TimeWise reviews your request</div>
            <div className="res-meta">Your topic, plus the course and task you picked.</div>
          </div>
          <div className="res-card">
            <div className="res-card-title">2. Resources are ranked for you</div>
            <div className="res-meta">
              By how well each one matches your topic, course, format, and difficulty.
            </div>
          </div>
          <div className="res-card">
            <div className="res-card-title">3. You review and give feedback</div>
            <div className="res-meta">Open any resource and tell TimeWise if it helped.</div>
          </div>
        </div>
      </section>
    </>
  );
}

function ResultsScreen({ request, result, courses, tasks, feedback, notice, onEdit, onFeedback }) {
  const general = result.fallback_used;
  const items = result.recommendations;
  const course = courses.find((c) => c.id === request.courseId);
  const task = tasks.find((t) => t.id === request.taskId);

  return (
    <>
      <div className="res-head">
        <div>
          <h1>Recommended Learning Resources</h1>
          <div className="subtext">
            {general
              ? 'No resource closely matched your topic, so these are general study resources.'
              : 'Resources chosen for your request, ranked from most to least relevant.'}
          </div>
        </div>
        <button type="button" className="btn" onClick={onEdit}>Edit Request</button>
      </div>

      {notice && <div className="res-notice" role="status">{notice}</div>}

      {general && items.length > 0 && (
        <div className="res-banner">
          <strong>Showing general recommendations</strong>
          Nothing in the TimeWise resource catalog matched &quot;{result.topic}&quot; closely. These
          resources are not personalized. Try a more specific topic, such as a concept name.
        </div>
      )}

      <section className="res-summary">
        <div>
          <div className="res-summary-title">{result.topic}</div>
          <div className="res-meta">
            {course ? courseLabel(course) : 'Any course'}
            {task ? ` · Related task: ${task.title}` : ''}
          </div>
        </div>
        <div className="badge">
          {general ? 'General results' : `${items.length} resource${items.length === 1 ? '' : 's'} found`}
        </div>
      </section>

      <section className="res-grid">
        <div>
          {items.length === 0 && (
            <div className="res-card">
              <div className="res-card-title">No resources available</div>
              <div className="res-meta">
                The TimeWise resource catalog is empty, so there is nothing to recommend yet.
              </div>
            </div>
          )}

          {items.map((item, index) => {
            const r = item.resource;
            return (
              <div className="res-item" key={r.id}>
                <div>
                  <div className="res-card-title">{r.title}</div>
                  <div className="res-meta">{resourceMeta(r)}</div>
                  <div className="res-why">
                    {general ? '' : 'Why this? '}{formatReasons(item.reasons)}
                  </div>
                </div>
                <div className="res-actions">
                  <span className="badge">{matchLabel(item, index)}</span>
                  <a className="btn small primary" href={r.url} target="_blank" rel="noopener noreferrer">
                    Open Resource
                  </a>
                  <button type="button" className="btn small" onClick={() => onFeedback(item, index)}>
                    {feedbackLabel(feedback[r.id])}
                  </button>
                </div>
              </div>
            );
          })}
        </div>

        <div className="panel">
          <h2>About these results</h2>
          <p className="res-panel-sub">
            Resources open on the provider&apos;s site. TimeWise does not copy provider content.
          </p>
          <div className="res-card">
            <div className="res-card-title">Not what you needed?</div>
            <div className="res-meta">
              Edit your request to change the topic or format, or give feedback on a resource.
            </div>
          </div>
          <div className="btn-row">
            <button type="button" className="btn small" onClick={onEdit}>Edit Request</button>
          </div>
        </div>
      </section>

      <div className="res-footer">
        <div className="res-meta">Recommendations do not change your study plan.</div>
        <Link className="btn primary" to="/">Back to Dashboard</Link>
      </div>
    </>
  );
}

function FeedbackScreen({ item, index, saved, saving, saveError, onCancel, onSubmit }) {
  const resource = item.resource;
  const [rating, setRating] = useState(saved && !saved.helpful ? 'not' : 'helpful');
  const [reason, setReason] = useState('');
  const [comment, setComment] = useState('');
  const reasons = rating === 'helpful' ? HELPFUL_REASONS : NOT_HELPFUL_REASONS;

  return (
    <>
      <div className="res-head">
        <div>
          <h1>Was This Resource Helpful?</h1>
          <div className="subtext">Your feedback helps TimeWise recommend better resources for you.</div>
        </div>
        <button type="button" className="btn" onClick={onCancel}>Back to Results</button>
      </div>

      <section className="res-summary">
        <div>
          <div className="res-summary-title">{resource.title}</div>
          <div className="res-meta">{resourceMeta(resource)}</div>
        </div>
        <div className="badge">{matchLabel(item, index)}</div>
      </section>

      <section className="panel" style={{ maxWidth: 640 }}>
        <h2>Your Feedback</h2>
        <p className="res-panel-sub">
          Takes less than a minute. Only you can see your feedback.
          {saved ? ' Submitting again replaces your earlier feedback.' : ''}
        </p>

        <div className="res-rating">
          <button type="button" className={rating === 'helpful' ? 'res-rate selected' : 'res-rate'}
            onClick={() => { setRating('helpful'); setReason(''); }}>Helpful</button>
          <button type="button" className={rating === 'not' ? 'res-rate selected' : 'res-rate'}
            onClick={() => { setRating('not'); setReason(''); }}>Not helpful</button>
        </div>

        <div className="res-field">
          <span className="res-label">
            {rating === 'helpful' ? 'What made it useful? (optional)' : 'What went wrong? (optional)'}
          </span>
          <Chips options={reasons} value={reason} onChange={setReason} />
        </div>

        <div className="res-field">
          <label htmlFor="res-comment">Comments (optional)</label>
          <textarea id="res-comment" className="res-textarea" value={comment}
            maxLength={400}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Add anything else about this resource." />
        </div>

        {saveError && <div className="res-error" role="alert">{saveError}</div>}

        <div className="btn-row">
          <button type="button" className="btn primary" disabled={saving}
            onClick={() => onSubmit({ helpful: rating === 'helpful', reason, comment })}>
            {saving ? 'Saving...' : 'Submit Feedback'}
          </button>
          <button type="button" className="btn" onClick={onCancel}>Cancel</button>
        </div>
      </section>
    </>
  );
}

export default function ResourceRequest() {
  const [screen, setScreen] = useState('request'); // request | results | feedback
  const [request, setRequest] = useState({
    courseId: '', taskId: NO_TASK, topic: '', level: LEVELS[1].label, format: FORMATS[0].label, notes: '',
  });
  const [courses, setCourses] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [loadError, setLoadError] = useState('');
  const [result, setResult] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState('');
  const [feedback, setFeedback] = useState({}); // resource_id -> saved feedback
  const [active, setActive] = useState(null); // { item, index }
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [notice, setNotice] = useState('');

  // Load the student's real courses, tasks and saved feedback.
  useEffect(() => {
    let cancelled = false;

    Promise.all([listCourses(), listAcademicTasks(), listResourceFeedback()])
      .then(([courseList, taskList, feedbackList]) => {
        if (cancelled) return;
        setCourses(courseList);
        setTasks(taskList);
        setFeedback(Object.fromEntries(feedbackList.map((f) => [f.resource_id, f])));
        if (courseList.length > 0) {
          setRequest((current) => (current.courseId ? current : { ...current, courseId: courseList[0].id }));
        }
      })
      .catch((error) => {
        if (!cancelled) {
          setLoadError(`Could not load your courses and saved feedback. ${error.message}`);
        }
      });

    return () => { cancelled = true; };
  }, []);

  const findResources = async () => {
    setSubmitting(true);
    setSubmitError('');
    setNotice('');

    try {
      const data = await requestRecommendations({
        topic: request.topic.trim(),
        course_id: request.courseId || null,
        task_id: request.taskId || null,
        difficulty: LEVELS.find((l) => l.label === request.level)?.difficulty,
        preferred_format: FORMATS.find((f) => f.label === request.format)?.value,
        notes: request.notes,
      });
      setResult(data);
      setScreen('results');
    } catch (error) {
      setSubmitError(error.message);
    } finally {
      setSubmitting(false);
    }
  };

  const submitFeedback = async ({ helpful, reason, comment }) => {
    const resource = active.item.resource;
    setSaving(true);
    setSaveError('');

    try {
      const saved = await saveResourceFeedback({
        resourceId: resource.id,
        helpful,
        topic: result.topic,
        comment: [reason, comment.trim()].filter(Boolean).join('. '),
      });
      setFeedback((current) => ({ ...current, [saved.resource_id]: saved }));
      setNotice(`Thanks. Your feedback on "${resource.title}" was saved.`);
      setScreen('results');
    } catch (error) {
      setSaveError(error.message);
    } finally {
      setSaving(false);
    }
  };

  if (screen === 'feedback' && active) {
    return (
      <FeedbackScreen
        item={active.item}
        index={active.index}
        saved={feedback[active.item.resource.id]}
        saving={saving}
        saveError={saveError}
        onCancel={() => setScreen('results')}
        onSubmit={submitFeedback}
      />
    );
  }

  if (screen === 'results' && result) {
    return (
      <ResultsScreen
        request={request}
        result={result}
        courses={courses}
        tasks={tasks}
        feedback={feedback}
        notice={notice}
        onEdit={() => { setNotice(''); setScreen('request'); }}
        onFeedback={(item, index) => {
          setActive({ item, index });
          setSaveError('');
          setNotice('');
          setScreen('feedback');
        }}
      />
    );
  }

  return (
    <RequestScreen
      request={request}
      setRequest={setRequest}
      courses={courses}
      tasks={tasks}
      loadError={loadError}
      submitting={submitting}
      submitError={submitError}
      onSubmit={findResources}
    />
  );
}
