from datetime import date

from fastapi import APIRouter, HTTPException, status

from app.auth import CurrentUserDep, Role, linked_student_ids, resolve_student_id
from app.deps import DB
from app.schemas import DailyReportGenerateRequest
from app.services.reports import generate_daily_report

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/daily")
def daily_reports(
    user: CurrentUserDep,
    db: DB,
    student_id: str | None = None,
    start: date | None = None,
    end: date | None = None,
    limit: int = 30,
) -> list[dict]:
    """Daily reports for one student, or for all linked children when a parent omits student_id."""
    if user.role == Role.parent and not student_id:
        ids = linked_student_ids(db, user.id)
        if not ids:
            return []
        query = db.table("daily_reports").select("*").in_("student_id", ids)
    else:
        query = db.table("daily_reports").select("*").eq("student_id", resolve_student_id(db, user, student_id))
    if start:
        query = query.gte("report_date", start.isoformat())
    if end:
        query = query.lte("report_date", end.isoformat())
    return query.order("report_date", desc=True).limit(min(limit, 365)).execute().data


@router.post("/daily/generate")
def generate_report(body: DailyReportGenerateRequest, user: CurrentUserDep, db: DB) -> dict:
    """Build (or rebuild) one student's daily report on demand. Parents: linked children only."""
    if user.role == Role.student:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Students cannot generate reports")
    if user.role == Role.parent and body.student_id not in linked_student_ids(db, user.id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed to access this student")
    return generate_daily_report(db, body.student_id, body.report_date or date.today())
