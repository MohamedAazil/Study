"""Daily report generation: aggregate a student's tasks for a date into daily_reports."""

from datetime import date

from supabase import Client


def build_report(student_id: str, report_date: date, tasks: list[dict], subjects: dict[str, str]) -> dict:
    total = len(tasks)
    completed = sum(1 for t in tasks if t["completed"])
    rate = round(100 * completed / total, 2) if total else 0.0
    details = [
        {
            "task_id": t["id"],
            "title": t["title"],
            "subject": subjects.get(t.get("subject_id") or "", None),
            "completed": t["completed"],
        }
        for t in tasks
    ]
    if total == 0:
        summary = "No tasks were scheduled today."
    else:
        pending = [d["title"] for d in details if not d["completed"]]
        summary = f"Completed {completed} of {total} tasks ({rate:g}%)."
        if pending:
            summary += f" Pending: {', '.join(pending[:5])}{'…' if len(pending) > 5 else ''}."
    return {
        "student_id": student_id,
        "report_date": report_date.isoformat(),
        "total_tasks": total,
        "completed_tasks": completed,
        "completion_rate": rate,
        "summary": summary,
        "details": details,
    }


def generate_daily_report(db: Client, student_id: str, report_date: date) -> dict:
    """Build the report for one student/date and upsert it on (student_id, report_date)."""
    tasks = (
        db.table("tasks")
        .select("id,title,subject_id,completed")
        .eq("student_id", student_id)
        .eq("due_date", report_date.isoformat())
        .execute()
        .data
    )
    subject_rows = db.table("subjects").select("id,name").eq("student_id", student_id).execute().data
    report = build_report(student_id, report_date, tasks, {s["id"]: s["name"] for s in subject_rows})
    saved = db.table("daily_reports").upsert(report, on_conflict="student_id,report_date").execute().data
    return saved[0] if saved else report
