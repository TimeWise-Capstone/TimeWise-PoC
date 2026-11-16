import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  useFa3Dashboard,
  Fa3Notices,
  Fa3TaskQueue,
  Fa3TodayBlocks,
  Fa3LoadError,
  formatMinutes,
  parseDate,
  UNAVAILABLE,
  HEATMAP_DAYS,
} from './Dashboard.jsx';

// FA3 overview (/). All figures come from the same saved courses, tasks and
// latest study plan as /analytics; see Dashboard.jsx for the derivations.

const UPCOMING_WORK_LIMIT = 3;

const WORKLOAD_LABEL = {
  heavy: 'Heavy',
  moderate: 'Moderate',
  light: 'Light',
  none: 'None',
};

const functionalAreas = [
  { title: 'Courses & Academic Data', text: 'Create, review, and confirm academic information.', to: '/courses' },
  { title: 'Study Planning', text: 'Review priorities, recommended study blocks, and explanations.', to: '/study-plan' },
  { title: 'Analytics', text: 'Understand workload, progress, and study patterns.', to: '/analytics' },
  { title: 'Learning Resources', text: 'Request relevant support for difficult topics or tasks.', to: '/resources' },
];

function greeting(now) {
  const hour = now.getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 18) return 'Good afternoon';
  return 'Good evening';
}

function FunctionalAreas() {
  return (
    <>
      <div className="section-title">TimeWise Functional Areas</div>
      <section className="functional-areas">
        {functionalAreas.map((fa) => (
          <Link className="fa-card" to={fa.to} key={fa.title}>
            <strong>{fa.title}</strong>
            <span>{fa.text}</span>
          </Link>
        ))}
      </section>
    </>
  );
}

function Overview({ data, derived, now }) {
  const hasPlan = Boolean(data.plan);
  const { pendingTasks, heatmapEnd, heatmap } = derived;

  const deadlinesThisWeek = pendingTasks.filter((t) => {
    const due = parseDate(t.due_at);
    return due && due >= now && due < heatmapEnd;
  }).length;
  const scheduledThisWeek = heatmap.reduce((sum, day) => sum + day.minutes, 0);
  const todayLevel = heatmap[0]?.level;

  const stats = [
    { label: 'Upcoming Deadlines', value: deadlinesThisWeek, meta: `Pending, due in the next ${HEATMAP_DAYS} days` },
    { label: `Scheduled Next ${HEATMAP_DAYS} Days`, value: hasPlan ? formatMinutes(scheduledThisWeek) : UNAVAILABLE, meta: 'From saved study blocks' },
    { label: 'Pending Tasks', value: pendingTasks.length, meta: 'Effort remaining' },
    { label: "Today's Workload", value: hasPlan && todayLevel ? WORKLOAD_LABEL[todayLevel] : UNAVAILABLE, meta: 'Heavy > 4h, moderate > 2h' },
  ];

  return (
    <>
      <Fa3Notices data={data} />

      <div className="section-title">Academic Overview</div>
      <section className="stats" aria-label="Academic overview">
        {stats.map((s) => (
          <div className="stat" key={s.label}>
            <div className="stat-label">{s.label}</div>
            <div className="stat-value">{s.value}</div>
            <div className="task-meta">{s.meta}</div>
          </div>
        ))}
      </section>

      <section className="grid">
        <div className="panel">
          <h2>Upcoming Work</h2>
          <Fa3TaskQueue data={data} derived={derived} limit={UPCOMING_WORK_LIMIT} />
        </div>

        <div className="panel">
          <h2>Today&apos;s Study Plan</h2>
          <Fa3TodayBlocks data={data} derived={derived} now={now} />
          <div className="btn-row">
            <Link className="btn primary" to="/study-plan">View Study Plan</Link>
            <Link className="btn" to="/analytics">View Analytics</Link>
            <Link className="btn" to="/courses">Review Courses</Link>
          </div>
        </div>
      </section>
    </>
  );
}

export default function MainDashboard() {
  const [reloadKey, setReloadKey] = useState(0);
  const { data, derived, now } = useFa3Dashboard(reloadKey);

  return (
    <>
      <h1>{greeting(now)}</h1>
      <div className="subtext">
        Here is your current academic workload and today&apos;s recommended plan.
      </div>

      {data.status === 'loading' && (
        <div role="status" aria-live="polite" className="subtext">
          Loading your saved courses, tasks and study plan…
        </div>
      )}

      {data.status === 'error' && (
        <Fa3LoadError message={data.message} onRetry={() => setReloadKey((k) => k + 1)} />
      )}

      {data.status === 'ready' && <Overview data={data} derived={derived} now={now} />}

      <FunctionalAreas />
    </>
  );
}
