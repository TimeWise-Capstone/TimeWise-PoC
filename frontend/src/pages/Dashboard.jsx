import { useState, useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
    listCourses,
    listAcademicTasks,
    getLatestPersistentStudyPlan,
} from '../services/planningApi';
import {
    getPlanAdherence,
    getStudyStreak,
    getStudyTimeSummary,
    getReminderPreferences,
    saveReminderPreferences,
    getRecoveryNotice,
} from '../services/analyticsApi';
import { REMINDER_PREFS_CHANGED } from '../services/reminders.js';

// FA3 — Student Experience & Analytics (Rowan McFaul).
// Every figure on this page is derived from persisted TimeWise data:
// saved courses, saved academic tasks and the latest saved study plan.
// Adherence, streaks and time totals come from the FA3 analytics API.
// Reminders: in-app banners are delivered by StudyReminderBanner (shown on
// every page); email and push are saved preferences only, not yet sent.
//
// The data loader, derivations and small display components below are
// exported so MainDashboard.jsx (/) shows exactly the same numbers.

export const HEATMAP_DAYS = 7;
const HEAVY_DAY_MINUTES = 4 * 60;
const MODERATE_DAY_MINUTES = 2 * 60;
const CLOCK_TICK_MS = 60 * 1000;
export const UNAVAILABLE = '—';

// ---------- Date helpers (all in the browser's local time) ----------

export function parseDate(value) {
    if (!value) return null;
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? null : date;
}

function startOfLocalDay(date) {
    const day = new Date(date);
    day.setHours(0, 0, 0, 0);
    return day;
}

// setDate keeps local midnight correct across daylight-saving changes.
export function addLocalDays(date, days) {
    const next = new Date(date);
    next.setDate(next.getDate() + days);
    return next;
}

function overlapMinutes(start, end, rangeStart, rangeEnd) {
    const from = Math.max(start.getTime(), rangeStart.getTime());
    const to = Math.min(end.getTime(), rangeEnd.getTime());
    return to > from ? (to - from) / 60000 : 0;
}

export function formatMinutes(minutes) {
    const total = Math.round(minutes);
    const hours = Math.floor(total / 60);
    const rest = total % 60;
    if (hours === 0) return `${rest}m`;
    return rest === 0 ? `${hours}h` : `${hours}h ${rest}m`;
}

function formatTime(date) {
    return date.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}

function formatDay(date) {
    return date.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' });
}

function formatDateTime(date) {
    return `${formatDay(date)}, ${formatTime(date)}`;
}

// ---------- Task / block helpers ----------

function remainingMinutes(task) {
    const value = Number(task.remaining_effort_minutes);
    return Number.isFinite(value) ? value : null;
}

// A task with no remaining effort is the only "complete" signal we store.
function isPending(task) {
    const remaining = remainingMinutes(task);
    return remaining !== null && remaining > 0;
}

function blockStatus(block, now) {
    if (now < block.start) return 'Upcoming';
    if (now >= block.end) return 'Elapsed';
    return 'In Progress';
}

function workloadLevel(minutes) {
    if (minutes > HEAVY_DAY_MINUTES) return 'heavy';
    if (minutes > MODERATE_DAY_MINUTES) return 'moderate';
    if (minutes > 0) return 'light';
    return 'none';
}

const LEVEL_LABEL = {
    heavy: 'Heavy (over 4h)',
    moderate: 'Moderate (over 2h)',
    light: 'Light',
    none: 'No study scheduled',
};

// Greyscale only (Digital Paper); the text label carries the meaning.
const LEVEL_STYLE = {
    heavy: { background: 'var(--soft)', border: '2px solid var(--text)' },
    moderate: { background: 'var(--soft)', border: '1px solid var(--border-dark)' },
    light: { background: 'var(--panel)', border: '1px solid var(--border-dark)' },
    none: { background: 'var(--panel)', border: '1px dashed var(--border)' },
};

export const noticeStyle = {
    border: '1px solid var(--border-dark)',
    background: 'var(--soft)',
    color: 'var(--text)',
    padding: '10px 12px',
    borderRadius: '4px',
    margin: '0 0 16px',
    fontSize: '14px',
};

const emptyTextStyle = { color: 'var(--muted)', fontSize: '14px', margin: '12px 0' };

// ---------- Data loading ----------

export function useFa3Data(reloadKey) {
    const [state, setState] = useState({ status: 'loading' });

    useEffect(() => {
        let cancelled = false;
        setState({ status: 'loading' });

        Promise.allSettled([
            listCourses(),
            listAcademicTasks(),
            getLatestPersistentStudyPlan(),
        ]).then(([coursesResult, tasksResult, planResult]) => {
            if (cancelled) return;

            // Tasks are the core dataset: without them nothing is meaningful.
            if (tasksResult.status === 'rejected') {
                setState({
                    status: 'error',
                    message: tasksResult.reason?.message || 'Academic tasks could not be loaded.',
                });
                return;
            }

            const warnings = [];
            const coursesLoaded = coursesResult.status === 'fulfilled';
            if (!coursesLoaded) {
                warnings.push('Courses could not be loaded, so course codes are not shown.');
            }

            let plan = null;
            let planMissing = false;
            let planFailed = false;
            if (planResult.status === 'fulfilled') {
                plan = planResult.value;
            } else if (planResult.reason?.status === 404) {
                planMissing = true; // No saved plan yet: an empty state, not an error.
            } else {
                planFailed = true;
                warnings.push('The latest study plan could not be loaded, so plan-based figures show "—".');
            }

            setState({
                status: 'ready',
                courses: coursesLoaded && Array.isArray(coursesResult.value) ? coursesResult.value : [],
                coursesLoaded,
                tasks: Array.isArray(tasksResult.value) ? tasksResult.value : [],
                plan,
                planMissing,
                planFailed,
                warnings,
            });
        });

        return () => {
            cancelled = true;
        };
    }, [reloadKey]);

    return state;
}

export function useNow() {
    const [now, setNow] = useState(() => new Date());
    useEffect(() => {
        const timer = setInterval(() => setNow(new Date()), CLOCK_TICK_MS);
        return () => clearInterval(timer);
    }, []);
    return now;
}

// ---------- Derived analytics (pure) ----------

export function deriveDashboard(data, now) {
    const { courses, tasks, plan } = data;
    const courseById = new Map(courses.map((c) => [c.id, c]));
    const taskById = new Map(tasks.map((t) => [t.id, t]));

    const pendingTasks = tasks.filter(isPending);
    const completeCount = tasks.filter((t) => remainingMinutes(t) === 0).length;

    const upcomingDeadlines = pendingTasks
        .map((t) => ({ task: t, due: parseDate(t.due_at) }))
        .filter((x) => x.due && x.due >= now)
        .sort((a, b) => a.due - b.due);
    const overdueCount = pendingTasks.filter((t) => {
        const due = parseDate(t.due_at);
        return due && due < now;
    }).length;

    const priorityByTask = new Map((plan?.priorities || []).map((p) => [p.task_id, p]));
    const dueTime = (t) => parseDate(t.due_at)?.getTime() ?? Infinity;
    const priorityQueue = [...pendingTasks].sort((a, b) => {
        const pa = priorityByTask.get(a.id);
        const pb = priorityByTask.get(b.id);
        if (pa && pb) return pa.rank - pb.rank;
        if (pa) return -1;
        if (pb) return 1;
        return dueTime(a) - dueTime(b);
    });

    const blocks = (plan?.blocks || [])
        .map((b) => ({
            ...b,
            start: parseDate(b.interval?.start_at),
            end: parseDate(b.interval?.end_at),
        }))
        .filter((b) => b.start && b.end && b.end > b.start)
        .sort((a, b) => a.start - b.start);

    const todayStart = startOfLocalDay(now);
    const tomorrowStart = addLocalDays(todayStart, 1);

    const todayBlocks = blocks
        .map((b) => ({ ...b, todayMinutes: overlapMinutes(b.start, b.end, todayStart, tomorrowStart) }))
        .filter((b) => b.todayMinutes > 0);
    const scheduledTodayMinutes = todayBlocks.reduce((sum, b) => sum + b.todayMinutes, 0);

    // Heatmap: minutes are split across local midnights so each day gets its share.
    const heatmapEnd = addLocalDays(todayStart, HEATMAP_DAYS);
    const heatmap = Array.from({ length: HEATMAP_DAYS }, (_, i) => {
        const dayStart = addLocalDays(todayStart, i);
        const dayEnd = addLocalDays(todayStart, i + 1);
        const minutes = blocks.reduce((sum, b) => sum + overlapMinutes(b.start, b.end, dayStart, dayEnd), 0);
        const dueTasks = tasks.filter((t) => {
            const due = parseDate(t.due_at);
            return due && due >= dayStart && due < dayEnd;
        });
        return { dayStart, minutes, level: workloadLevel(minutes), dueTasks };
    });
    const blocksOutsideWindow = blocks.filter((b) => b.end <= todayStart || b.start >= heatmapEnd).length;

    return {
        courseById,
        taskById,
        pendingTasks,
        completeCount,
        nextDeadline: upcomingDeadlines[0] || null,
        upcomingDeadlines,
        overdueCount,
        priorityByTask,
        priorityQueue,
        blocks,
        todayStart,
        tomorrowStart,
        heatmapEnd,
        todayBlocks,
        scheduledTodayMinutes,
        heatmap,
        blocksOutsideWindow,
    };
}

export function useFa3Dashboard(reloadKey) {
    const data = useFa3Data(reloadKey);
    const now = useNow();
    const derived = useMemo(
        () => (data.status === 'ready' ? deriveDashboard(data, now) : null),
        [data, now],
    );
    return { data, derived, now };
}

// ---------- Shared display components ----------

function describeTask(task, courseById, coursesLoaded) {
    const parts = [];
    if (coursesLoaded) parts.push(courseById.get(task.course_id)?.code || 'Unknown course');
    const due = parseDate(task.due_at);
    parts.push(due ? `Due ${formatDateTime(due)}` : 'No due date');
    const weight = Number(task.weight_percent);
    if (task.weight_percent != null && Number.isFinite(weight)) parts.push(`Weight ${weight}%`);
    const remaining = remainingMinutes(task);
    if (remaining !== null) parts.push(`${formatMinutes(remaining)} remaining`);
    return parts.join(' · ');
}

export function Fa3Notices({ data }) {
    const { plan, planMissing, coursesLoaded, courses, warnings } = data;
    const evaluated = parseDate(plan?.evaluated_at);
    const total = Number(plan?.total_scheduled_minutes);
    return (
        <>
            {warnings.map((w) => (
                <div key={w} role="alert" style={noticeStyle}>{w}</div>
            ))}
            {coursesLoaded && courses.length === 0 && (
                <div role="status" style={noticeStyle}>
                    No courses saved yet. <Link to="/courses">Add a course</Link> to start building your plan.
                </div>
            )}
            {planMissing && (
                <div role="status" style={noticeStyle}>
                    No saved study plan yet. <Link to="/study-plan">Generate a plan on Study Plan</Link> to see
                    priorities, study blocks and workload.
                </div>
            )}
            {plan && plan.explanation_available === false && (
                <div role="status" style={noticeStyle}>
                    This plan was saved before priority explanations were recorded. Ranks and study blocks are
                    shown, but scores and reasons are unavailable. Regenerate it on{' '}
                    <Link to="/study-plan">Study Plan</Link> to refresh them.
                </div>
            )}
            {plan && (
                <div className="subtext" style={{ marginTop: 0 }}>
                    Latest plan evaluated {evaluated ? formatDateTime(evaluated) : UNAVAILABLE}
                    {' · '}
                    {Number.isFinite(total) ? `${formatMinutes(total)} scheduled in total` : `${UNAVAILABLE} scheduled`}
                </div>
            )}
        </>
    );
}

export function Fa3TaskQueue({ data, derived, limit }) {
    const { tasks, plan, coursesLoaded } = data;
    const { priorityQueue, priorityByTask, courseById } = derived;
    const shown = limit ? priorityQueue.slice(0, limit) : priorityQueue;
    const hidden = priorityQueue.length - shown.length;

    return (
        <>
            <div className="task-meta" style={{ marginBottom: '8px' }}>
                {plan ? 'Ordered by latest plan rank; unranked tasks follow by due date.' : 'Ordered by due date (no plan rank available).'}
            </div>
            {tasks.length === 0 ? (
                <p style={emptyTextStyle}>No academic tasks saved yet.</p>
            ) : priorityQueue.length === 0 ? (
                <p style={emptyTextStyle}>Every saved task has no remaining effort.</p>
            ) : (
                shown.map((t) => {
                    const priority = priorityByTask.get(t.id);
                    const score = Number(priority?.total_score);
                    const showScore = plan?.explanation_available !== false && priority?.total_score != null && Number.isFinite(score);
                    return (
                        <div className="task" key={t.id}>
                            <div>
                                <div className="task-name">{t.title}</div>
                                <div className="task-meta">{describeTask(t, courseById, coursesLoaded)}</div>
                            </div>
                            <div className="badge">
                                {priority ? `Rank ${priority.rank}${showScore ? ` · Score ${score}` : ''}` : 'Not ranked'}
                            </div>
                        </div>
                    );
                })
            )}
            {hidden > 0 && (
                <p className="task-meta">
                    {hidden} more pending task{hidden === 1 ? '' : 's'} on <Link to="/analytics">Analytics</Link>.
                </p>
            )}
        </>
    );
}

export function Fa3TodayBlocks({ data, derived, now }) {
    const { plan, planFailed } = data;
    const { blocks, todayBlocks, taskById, todayStart, tomorrowStart } = derived;

    if (!plan) {
        return <p style={emptyTextStyle}>{planFailed ? 'Study blocks are unavailable.' : 'No saved study plan yet.'}</p>;
    }
    if (blocks.length === 0) {
        return <p style={emptyTextStyle}>The latest plan has no scheduled study blocks.</p>;
    }
    if (todayBlocks.length === 0) {
        return <p style={emptyTextStyle}>No study blocks scheduled for today.</p>;
    }

    return todayBlocks.map((b) => {
        const start = b.start < todayStart ? formatDateTime(b.start) : formatTime(b.start);
        const end = b.end > tomorrowStart ? formatDateTime(b.end) : formatTime(b.end);
        const splitAcrossDays = Math.round(b.todayMinutes) !== Math.round((b.end - b.start) / 60000);
        return (
            <div className="study-block" key={b.id}>
                <div className="study-time">{`${start} – ${end}`}</div>
                <div className="study-task">
                    {taskById.get(b.task_id)?.title || 'Unknown task'}
                    {' — '}
                    {splitAcrossDays ? `${formatMinutes(b.todayMinutes)} today` : formatMinutes(b.todayMinutes)}
                    {' — '}
                    <strong>{blockStatus(b, now)}</strong>
                </div>
            </div>
        );
    });
}

export function Fa3LoadError({ message, onRetry }) {
    return (
        <>
            <div role="alert" style={noticeStyle}>
                <strong>Your dashboard could not be loaded.</strong> {message}
            </div>
            <button className="btn" type="button" onClick={onRetry}>
                Try again
            </button>
        </>
    );
}

// ---------- Component ----------

export default function Dashboard() {
    const [activeTab, setActiveTab] = useState('dashboard'); // 'dashboard' | 'reminders' | 'heatmap'
    const [reloadKey, setReloadKey] = useState(0);
    const { data, derived, now } = useFa3Dashboard(reloadKey);
    const [analytics, setAnalytics] = useState({ status: 'loading' });
    const [recovery, setRecovery] = useState(null);

    const [leadTime, setLeadTime] = useState('15');
    const [channels, setChannels] = useState({ banner: false, email: false, push: false });
    const [prefsStatus, setPrefsStatus] = useState('loading');
    const [prefsMessage, setPrefsMessage] = useState('');

    useEffect(() => {
        let cancelled = false;
        getReminderPreferences()
            .then((prefs) => {
                if (cancelled) return;
                setLeadTime(String(prefs.lead_time_minutes));
                setChannels({
                    banner: Boolean(prefs.in_app_enabled),
                    email: Boolean(prefs.email_summary_enabled),
                    push: Boolean(prefs.push_enabled),
                });
                setPrefsStatus('ready');
            })
            .catch((err) => {
                if (cancelled) return;
                setPrefsStatus('error');
                setPrefsMessage(err.message);
            });
        return () => {
            cancelled = true;
        };
    }, []);

    const handleSavePrefs = async () => {
        setPrefsStatus('saving');
        setPrefsMessage('');
        try {
            const saved = await saveReminderPreferences({
                lead_time_minutes: Number(leadTime),
                in_app_enabled: channels.banner,
                email_summary_enabled: channels.email,
                push_enabled: channels.push,
            });
            // Let the reminder banner pick up the new settings immediately.
            window.dispatchEvent(new CustomEvent(REMINDER_PREFS_CHANGED, { detail: saved }));
            setPrefsStatus('saved');
            setPrefsMessage('Preferences saved.');
        } catch (err) {
            setPrefsStatus('error');
            setPrefsMessage(err.message);
        }
    };

    useEffect(() => {
        let cancelled = false;
        Promise.all([
            getPlanAdherence(),
            getStudyStreak(),
            getStudyTimeSummary(),
            getRecoveryNotice(),
        ])
            .then(([adherence, streak, timeSummary, recoveryNotice]) => {
                if (cancelled) return;
                setAnalytics({
                    status: 'ready',
                    adherence,
                    streak,
                    timeSummary,
                });
                setRecovery(recoveryNotice);
            })
            .catch((err) => {
                if (cancelled) return;
                setAnalytics({ status: 'error', message: err.message });
            });
        return () => {
            cancelled = true;
        };
    }, [reloadKey]);

    if (data.status === 'loading') {
        return (
            <div className="fa3-module-container" role="status" aria-live="polite" style={{ padding: '40px', textAlign: 'center' }}>
                Loading your saved courses, tasks and study plan…
            </div>
        );
    }

    if (data.status === 'error') {
        return (
            <div className="fa3-module-container" style={{ padding: '24px 0' }}>
                <h1>Student Priority Dashboard</h1>
                <Fa3LoadError message={data.message} onRetry={() => setReloadKey((k) => k + 1)} />
            </div>
        );
    }

    const hasPlan = Boolean(data.plan);
    const {
        pendingTasks,
        completeCount,
        nextDeadline,
        overdueCount,
        blocks,
        todayBlocks,
        scheduledTodayMinutes,
        heatmap,
        blocksOutsideWindow,
    } = derived;

    const planNotices = <Fa3Notices data={data} />;

    const tabButton = (id, label) => (
        <button
            className={`btn ${activeTab === id ? 'primary' : ''}`}
            onClick={() => setActiveTab(id)}
            type="button"
            aria-pressed={activeTab === id}
        >
            {label}
        </button>
    );

    return (
        <div className="fa3-module-container">
            <div
                className="fa3-subnav"
                style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', marginBottom: '24px', borderBottom: '1px solid var(--border)', paddingBottom: '12px' }}
            >
                {tabButton('dashboard', 'Priority Dashboard')}
                {tabButton('reminders', 'Reminder Settings')}
                {tabButton('heatmap', 'Workload Heatmap')}
            </div>

            {/* VIEW 1: STUDENT PRIORITY DASHBOARD */}
            {activeTab === 'dashboard' && (
                <>
                    <h1>Student Priority Dashboard</h1>
                    <div className="subtext">
                        Your saved academic work, latest study-plan priorities and today&apos;s scheduled study blocks.
                    </div>

                    {planNotices}

                    {recovery && recovery.plan_is_stale && (
                        <div role="status" style={noticeStyle}>
                            Your study plan was generated on {formatDateTime(parseDate(recovery.plan_generated_at))} and FA2 has since reconciled remaining effort on your tasks. Regenerate your study plan from the Study Plan view to pick up the recovered schedule.
                        </div>
                    )}

                    <div className="section-title">Academic Overview</div>
                    <section className="stats" aria-label="Academic overview">
                        <div className="stat">
                            <div className="stat-label">Next Deadline</div>
                            <div className="stat-value" style={{ fontSize: '18px', marginTop: '8px' }}>
                                {nextDeadline ? formatDateTime(nextDeadline.due) : UNAVAILABLE}
                            </div>
                            {nextDeadline && <div className="task-meta">{nextDeadline.task.title}</div>}
                            {overdueCount > 0 && <div className="task-meta">{overdueCount} pending past due</div>}
                        </div>
                        <div className="stat">
                            <div className="stat-label">Pending Tasks</div>
                            <div className="stat-value">{pendingTasks.length}</div>
                            <div className="task-meta">{completeCount} with no effort remaining</div>
                        </div>
                        <div className="stat">
                            <div className="stat-label">Study Blocks Today</div>
                            <div className="stat-value">{hasPlan ? todayBlocks.length : UNAVAILABLE}</div>
                        </div>
                        <div className="stat">
                            <div className="stat-label">Scheduled Today</div>
                            <div className="stat-value">{hasPlan ? formatMinutes(scheduledTodayMinutes) : UNAVAILABLE}</div>
                        </div>
                    </section>

                    <div className="section-title">Progress</div>
                    <section className="stats" aria-label="Study progress">
                        <div className="stat">
                            <div className="stat-label">Actual vs Planned</div>
                            <div className="stat-value">
                                {analytics.status === 'ready'
                                    ? `${formatMinutes(analytics.timeSummary.actual_total_minutes)} / ${formatMinutes(analytics.timeSummary.planned_total_minutes)}`
                                    : UNAVAILABLE}
                            </div>
                            {analytics.status === 'ready' && (
                                <div className="task-meta">
                                    {analytics.timeSummary.on_track ? 'On track' : 'Behind estimated effort'}
                                </div>
                            )}
                        </div>
                        <div className="stat">
                            <div className="stat-label">Plan Adherence</div>
                            <div className="stat-value">
                                {analytics.status === 'ready'
                                    ? `${Math.round(analytics.adherence.adherence_ratio * 100)}%`
                                    : UNAVAILABLE}
                            </div>
                            {analytics.status === 'ready' && (
                                <div className="task-meta">
                                    {analytics.adherence.completed_tasks} / {analytics.adherence.total_tasks} tasks complete
                                </div>
                            )}
                        </div>
                        <div className="stat">
                            <div className="stat-label">Current Streak</div>
                            <div className="stat-value">
                                {analytics.status === 'ready'
                                    ? `${analytics.streak.current_day_streak}d`
                                    : UNAVAILABLE}
                            </div>
                            {analytics.status === 'ready' && (
                                <div className="task-meta">
                                    Longest: {analytics.streak.longest_day_streak}d in last {analytics.streak.streak_window_days}
                                </div>
                            )}
                        </div>
                        <div className="stat">
                            <div className="stat-label">Remaining Effort</div>
                            <div className="stat-value">
                                {analytics.status === 'ready'
                                    ? formatMinutes(analytics.timeSummary.remaining_total_minutes)
                                    : UNAVAILABLE}
                            </div>
                        </div>
                    </section>

                    <section className="grid">
                        <div className="panel">
                            <h2>Priority Task Queue</h2>
                            <Fa3TaskQueue data={data} derived={derived} />
                        </div>

                        <div className="panel">
                            <h2>Today&apos;s Scheduled Study Blocks</h2>
                            <Fa3TodayBlocks data={data} derived={derived} now={now} />
                            <div className="btn-row" style={{ marginTop: '16px' }}>
                                <Link className="btn primary" to="/study-plan">View Study Plan</Link>
                                <button className="btn" type="button" onClick={() => setActiveTab('heatmap')}>View Heatmap</button>
                            </div>
                        </div>
                    </section>
                </>
            )}

            {/* VIEW 2: STUDY REMINDER SETTINGS (persisted preferences) */}
            {activeTab === 'reminders' && (
                <>
                    <h1>Study Reminder Settings</h1>
                    <div className="subtext">
                        Choose how far ahead and where you want reminders for scheduled study blocks. Preferences are saved to your account.
                    </div>

                    <div className="panel" style={{ maxWidth: '750px', marginTop: '20px' }}>
                        <h2>Notification Preferences</h2>
                        {prefsStatus === 'error' && (
                            <div role="alert" style={noticeStyle}>
                                Could not load or save preferences: {prefsMessage}
                            </div>
                        )}
                        {prefsStatus === 'saved' && (
                            <div role="status" style={noticeStyle}>
                                {prefsMessage}
                            </div>
                        )}
                        <fieldset disabled={prefsStatus === 'loading' || prefsStatus === 'saving'} style={{ border: 'none', padding: 0, margin: 0 }}>
                            <legend className="stat-label" style={{ marginBottom: '6px', fontWeight: 'bold' }}>
                                Reminder options
                            </legend>
                            <div style={{ marginBottom: '16px' }}>
                                <label htmlFor="fa3-lead-time" className="stat-label" style={{ display: 'block', marginBottom: '6px' }}>
                                    Notification lead time
                                </label>
                                <select
                                    id="fa3-lead-time"
                                    value={leadTime}
                                    onChange={(e) => setLeadTime(e.target.value)}
                                    style={{ width: '100%', padding: '8px', border: '1px solid var(--border-dark)', borderRadius: '4px' }}
                                >
                                    <option value="15">15 minutes before block</option>
                                    <option value="30">30 minutes before block</option>
                                    <option value="60">1 hour before block</option>
                                </select>
                            </div>
                            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '14px' }}>
                                {[
                                    ['banner', 'In-app banner', 'Shown at the top of every TimeWise page before a study block starts.'],
                                    ['email', 'Daily summary email', null],
                                    ['push', 'Mobile push notification', null],
                                ].map(([key, label, hint]) => (
                                    <label key={key} style={hint ? undefined : { color: 'var(--tw-ink-muted)' }}>
                                        <input
                                            type="checkbox"
                                            checked={channels[key]}
                                            disabled={!hint}
                                            onChange={(e) => setChannels({ ...channels, [key]: e.target.checked })}
                                        />{' '}
                                        {label}
                                        {hint ? (
                                            <span className="task-meta" style={{ display: 'block', marginLeft: '22px' }}>{hint}</span>
                                        ) : (
                                            <span className="badge" style={{ marginLeft: '8px' }}>Coming later</span>
                                        )}
                                    </label>
                                ))}
                            </div>
                        </fieldset>
                        <div className="btn-row" style={{ marginTop: '16px' }}>
                            <button
                                type="button"
                                className="btn primary"
                                onClick={handleSavePrefs}
                                disabled={prefsStatus === 'loading' || prefsStatus === 'saving'}
                            >
                                {prefsStatus === 'saving' ? 'Saving...' : 'Save preferences'}
                            </button>
                            <button type="button" className="btn" onClick={() => setActiveTab('dashboard')}>Back to dashboard</button>
                        </div>
                    </div>
                </>
            )}

            {/* VIEW 3: WORKLOAD HEATMAP */}
            {activeTab === 'heatmap' && (
                <>
                    <h1>Weekly Workload Heatmap</h1>
                    <div className="subtext">
                        Study minutes for the next 7 days, computed from your saved study blocks in local time, with tasks due each day.
                    </div>

                    {planNotices}

                    <div className="panel" style={{ marginTop: '20px' }}>
                        <h2>Next 7 Days</h2>
                        <div className="task-meta">Heavy: over 4h scheduled. Moderate: over 2h. Blocks crossing midnight are split between days.</div>
                        <ul
                            aria-label="Daily workload for the next 7 days"
                            style={{ listStyle: 'none', padding: 0, display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: '8px', marginTop: '14px' }}
                        >
                            {heatmap.map((day) => (
                                <li
                                    key={day.dayStart.toISOString()}
                                    data-testid="fa3-heatmap-day"
                                    style={{ ...LEVEL_STYLE[hasPlan ? day.level : 'none'], borderRadius: '5px', padding: '12px 8px', textAlign: 'center', color: 'var(--text)' }}
                                >
                                    <div style={{ fontSize: '12px', color: 'var(--muted)', fontWeight: 'bold' }}>{formatDay(day.dayStart)}</div>
                                    <div style={{ fontSize: '18px', fontWeight: 'bold', margin: '8px 0' }}>
                                        {hasPlan ? formatMinutes(day.minutes) : UNAVAILABLE}
                                    </div>
                                    <div style={{ fontSize: '12px' }}>{hasPlan ? LEVEL_LABEL[day.level] : 'No plan data'}</div>
                                    <div style={{ fontSize: '12px', color: 'var(--muted)', marginTop: '6px' }}>
                                        {day.dueTasks.length === 0
                                            ? 'No tasks due'
                                            : `${day.dueTasks.length} due: ${day.dueTasks.map((t) => t.title).join(', ')}`}
                                    </div>
                                </li>
                            ))}
                        </ul>
                        {hasPlan && blocks.length === 0 && (
                            <p style={emptyTextStyle}>The latest plan has no scheduled study blocks.</p>
                        )}
                        {hasPlan && blocksOutsideWindow > 0 && (
                            <p className="task-meta">
                                {blocksOutsideWindow} saved block{blocksOutsideWindow === 1 ? ' is' : 's are'} outside this 7-day window and not shown.
                            </p>
                        )}
                    </div>
                </>
            )}
        </div>
    );
}
