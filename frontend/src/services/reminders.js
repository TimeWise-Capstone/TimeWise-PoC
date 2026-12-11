/**
 * FA3 in-app study reminders (pure logic, no React).
 *
 * A reminder is due for a saved study block when it starts within the
 * student's lead time:  start - lead <= now < start.
 */

export const REMINDER_PREFS_CHANGED = "timewise:reminder-preferences-changed";

function toDate(value) {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/**
 * @param {object|null} plan       latest saved plan ({ blocks: [...] })
 * @param {Array}       tasks      academic tasks (for titles)
 * @param {object|null} prefs      reminder preferences from the API
 * @param {Date}        now
 * @param {Set<string>} dismissed  block ids the student closed
 * @returns {Array<{ blockId, title, start, end, minutesUntil }>} soonest first
 */
export function dueReminders(plan, tasks, prefs, now, dismissed = new Set()) {
  if (!plan || !Array.isArray(plan.blocks) || !prefs?.in_app_enabled) return [];

  const leadMs = Math.max(0, Number(prefs.lead_time_minutes) || 0) * 60000;
  if (leadMs === 0) return [];

  const titles = new Map((tasks || []).map((t) => [t.id, t.title]));
  const nowMs = now.getTime();

  return plan.blocks
    .map((block) => {
      const start = toDate(block.interval?.start_at);
      const end = toDate(block.interval?.end_at);
      if (!start || !end || dismissed.has(block.id)) return null;
      const untilMs = start.getTime() - nowMs;
      if (untilMs <= 0 || untilMs > leadMs) return null;
      return {
        blockId: block.id,
        title: titles.get(block.task_id) || "Study block",
        start,
        end,
        minutesUntil: Math.ceil(untilMs / 60000),
      };
    })
    .filter(Boolean)
    .sort((a, b) => a.start - b.start);
}

export function describeWait(minutes) {
  if (minutes <= 1) return "in 1 minute";
  if (minutes < 60) return `in ${minutes} minutes`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  const h = hours === 1 ? "1 hour" : `${hours} hours`;
  return rest ? `in ${h} ${rest} min` : `in ${h}`;
}
