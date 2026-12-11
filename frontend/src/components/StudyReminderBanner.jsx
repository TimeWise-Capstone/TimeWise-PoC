import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { getReminderPreferences } from "../services/analyticsApi.js";
import {
  getLatestPersistentStudyPlan,
  listAcademicTasks,
} from "../services/planningApi.js";
import {
  describeWait,
  dueReminders,
  REMINDER_PREFS_CHANGED,
} from "../services/reminders.js";

// FA3 in-app study reminders. Shown at the top of every page when a saved
// study block starts within the student's lead time and "In-app banner"
// is enabled in Analytics -> Reminder Settings.

const TICK_MS = 30 * 1000;
const RELOAD_MS = 5 * 60 * 1000;
const DISMISSED_KEY = "timewise.reminders.dismissed";

function readDismissed() {
  try {
    return new Set(JSON.parse(localStorage.getItem(DISMISSED_KEY) || "[]"));
  } catch {
    return new Set();
  }
}

function writeDismissed(ids) {
  try {
    // Keep the list short; old block ids are useless once they start.
    localStorage.setItem(DISMISSED_KEY, JSON.stringify([...ids].slice(-50)));
  } catch {
    /* storage unavailable: dismissal lasts for this page view only */
  }
}

function formatTime(date) {
  return date.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

async function loadReminderData(prefsOverride) {
  const prefs = prefsOverride ?? (await getReminderPreferences());
  if (!prefs?.in_app_enabled) return { prefs, plan: null, tasks: [] };

  const [plan, tasks] = await Promise.all([
    getLatestPersistentStudyPlan().catch((err) => {
      if (err?.status === 404) return null;
      throw err;
    }),
    listAcademicTasks(),
  ]);
  return { prefs, plan, tasks };
}

export default function StudyReminderBanner() {
  const [data, setData] = useState(null);
  const [now, setNow] = useState(() => new Date());
  const [dismissed, setDismissed] = useState(readDismissed);

  const reload = useCallback((prefsOverride) => {
    let cancelled = false;
    loadReminderData(prefsOverride)
      .then((next) => {
        if (!cancelled) setData(next);
      })
      .catch(() => {
        // Reminders are ambient: a failed load shows no banner rather than
        // an error on every page. Analytics reports load errors itself.
        if (!cancelled) setData(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const cancelFirst = reload();
    let cancelLatest = cancelFirst;
    const timer = setInterval(() => {
      cancelLatest = reload();
    }, RELOAD_MS);

    function onPrefsChanged(event) {
      cancelLatest = reload(event.detail);
    }
    window.addEventListener(REMINDER_PREFS_CHANGED, onPrefsChanged);

    return () => {
      cancelFirst();
      cancelLatest();
      clearInterval(timer);
      window.removeEventListener(REMINDER_PREFS_CHANGED, onPrefsChanged);
    };
  }, [reload]);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), TICK_MS);
    return () => clearInterval(timer);
  }, []);

  const reminders = useMemo(
    () => (data ? dueReminders(data.plan, data.tasks, data.prefs, now, dismissed) : []),
    [data, now, dismissed],
  );

  if (reminders.length === 0) return null;

  function dismiss(blockId) {
    const next = new Set(dismissed);
    next.add(blockId);
    writeDismissed(next);
    setDismissed(next);
  }

  return (
    <section className="reminder-stack" aria-label="Study reminders">
      {reminders.map((r) => (
        <div key={r.blockId} className="reminder-banner" role="status" data-testid="study-reminder">
          <span className="reminder-icon" aria-hidden="true">⏰</span>
          <div className="reminder-text">
            <strong>{r.title}</strong> starts {describeWait(r.minutesUntil)}
            <span className="reminder-time">
              {" "}· {formatTime(r.start)} – {formatTime(r.end)}
            </span>
          </div>
          <Link className="reminder-link" to="/study-plan">Open plan</Link>
          <button
            type="button"
            className="reminder-dismiss"
            onClick={() => dismiss(r.blockId)}
            aria-label={`Dismiss reminder for ${r.title}`}
          >
            ×
          </button>
        </div>
      ))}
    </section>
  );
}
