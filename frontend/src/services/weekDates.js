export function dateForWeek(termStart, week) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(termStart ?? "") || !(week >= 1)) return "";

  const [year, month, day] = termStart.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day + (week - 1) * 7 + 4))
    .toISOString()
    .slice(0, 10);
}