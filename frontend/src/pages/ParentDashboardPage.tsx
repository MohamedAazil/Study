import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import { prettyDate } from "../lib/dates";
import type { DailyReport, UserProfile } from "../lib/types";

export default function ParentDashboardPage() {
  const [children, setChildren] = useState<UserProfile[]>([]);
  const [reports, setReports] = useState<DailyReport[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.auth
      .students()
      .then(setChildren)
      .catch((e: Error) => setError(e.message));
  }, []);

  const loadReports = useCallback(
    () => api.reports.daily(selected ? { student_id: selected } : {}).then(setReports),
    [selected],
  );

  useEffect(() => {
    loadReports().catch((e: Error) => setError(e.message));
  }, [loadReports]);

  const childName = (id: string) => {
    const c = children.find((x) => x.id === id);
    return c?.full_name || c?.email || "Student";
  };

  const generate = async () => {
    setGenerating(true);
    setError(null);
    try {
      const ids = selected ? [selected] : children.map((c) => c.id);
      for (const id of ids) {
        await api.reports.generate(id);
      }
      await loadReports();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not generate report");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div>
      <h1>Parent dashboard</h1>
      {error && <p className="error">{error}</p>}
      {children.length === 0 && (
        <div className="card muted">
          No linked students yet. Ask your child to link your account (by your email) from their profile, or ask a teacher.
        </div>
      )}
      <div className="card">
        <div className="row" style={{ marginBottom: "0.75rem" }}>
          <h2 style={{ margin: 0 }}>Daily reports</h2>
          <span className="spacer" />
          {children.length > 1 && (
            <select value={selected} onChange={(e) => setSelected(e.target.value)} disabled={generating}>
              <option value="">All children</option>
              {children.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.full_name || c.email}
                </option>
              ))}
            </select>
          )}
          <button onClick={generate} disabled={generating || children.length === 0}>
            {generating ? "Generating…" : "Generate today's report"}
          </button>
        </div>
        {reports.length === 0 && <p className="muted">No reports yet. Click "Generate today's report" to create one.</p>}
        {reports.map((r) => (
          <div key={r.id} className="question">
            <div className="row">
              <strong>{prettyDate(r.report_date)}</strong>
              {children.length > 1 && <span className="badge">{childName(r.student_id)}</span>}
              <span className="spacer" />
              <span>
                {r.completed_tasks}/{r.total_tasks} tasks ({Number(r.completion_rate)}%)
              </span>
            </div>
            <div className="bar" style={{ margin: "0.5rem 0" }}>
              <span style={{ width: `${Number(r.completion_rate)}%` }} />
            </div>
            {r.summary && <p className="small muted">{r.summary}</p>}
            {r.details.length > 0 && (
              <ul className="small">
                {r.details.map((d) => (
                  <li key={d.task_id}>
                    {d.completed ? "✅" : "⬜"} {d.title}
                    {d.subject ? ` — ${d.subject}` : ""}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
