from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.auth import CurrentUser, Role, get_current_user
from app.db.supabase import get_db
from app.main import app
from app.services.reports import build_report


class _Query:
    def __init__(self, db: "FakeDB", table: str):
        self.db, self.table, self.filters, self.op, self.payload = db, table, {}, "select", None

    def select(self, *_):
        return self

    def eq(self, column, value):
        self.filters[column] = value
        return self

    def upsert(self, row, on_conflict):
        self.op, self.payload, self.keys = "upsert", row, on_conflict.split(",")
        return self

    def execute(self):
        rows = self.db.tables.setdefault(self.table, [])
        if self.op == "upsert":
            match = [r for r in rows if all(r[k] == self.payload[k] for k in self.keys)]
            if match:
                match[0].update(self.payload)
                saved = match[0]
            else:
                saved = {"id": f"r{len(rows) + 1}", **self.payload}
                rows.append(saved)
            return type("Res", (), {"data": [dict(saved)]})
        data = [dict(r) for r in rows if all(r.get(k) == v for k, v in self.filters.items())]
        return type("Res", (), {"data": data})


class FakeDB:
    def __init__(self, tables):
        self.tables = tables

    def table(self, name):
        return _Query(self, name)


TODAY = date.today().isoformat()


@pytest.fixture
def db():
    return FakeDB(
        {
            "parent_student_links": [{"parent_id": "par-1", "student_id": "stu-1"}],
            "subjects": [{"id": "s1", "name": "Physics", "student_id": "stu-1"}],
            "tasks": [
                {
                    "id": "t1",
                    "title": "Read ch.3",
                    "subject_id": "s1",
                    "completed": True,
                    "student_id": "stu-1",
                    "due_date": TODAY,
                },
                {
                    "id": "t2",
                    "title": "Worksheet",
                    "subject_id": None,
                    "completed": False,
                    "student_id": "stu-1",
                    "due_date": TODAY,
                },
                {
                    "id": "t3",
                    "title": "Other kid",
                    "subject_id": None,
                    "completed": False,
                    "student_id": "stu-2",
                    "due_date": TODAY,
                },
            ],
            "daily_reports": [],
        }
    )


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _as(role: Role, user_id: str):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id=user_id, email=None, role=role)


def test_build_report_counts_and_summary():
    tasks = [
        {"id": "1", "title": "Read ch.3", "subject_id": "s1", "completed": True},
        {"id": "2", "title": "Worksheet", "subject_id": None, "completed": False},
    ]
    report = build_report("stu", date(2026, 11, 4), tasks, {"s1": "Physics"})
    assert (report["total_tasks"], report["completed_tasks"], report["completion_rate"]) == (2, 1, 50.0)
    assert report["details"][0]["subject"] == "Physics"
    assert "Pending: Worksheet" in report["summary"]


def test_build_report_empty_day():
    report = build_report("stu", date(2026, 11, 4), [], {})
    assert report["completion_rate"] == 0.0 and "No tasks" in report["summary"]


def test_parent_generates_for_linked_child(client, db):
    _as(Role.parent, "par-1")
    res = client.post("/reports/daily/generate", json={"student_id": "stu-1"})
    assert res.status_code == 200
    body = res.json()
    assert body["student_id"] == "stu-1" and body["report_date"] == TODAY
    assert (body["total_tasks"], body["completed_tasks"], body["completion_rate"]) == (2, 1, 50.0)
    assert [d["subject"] for d in body["details"]] == ["Physics", None]
    assert len(db.tables["daily_reports"]) == 1


def test_parent_cannot_generate_for_unlinked_student(client, db):
    _as(Role.parent, "par-1")
    res = client.post("/reports/daily/generate", json={"student_id": "stu-2"})
    assert res.status_code == 403
    assert db.tables["daily_reports"] == []


def test_student_cannot_generate(client):
    _as(Role.student, "stu-1")
    assert client.post("/reports/daily/generate", json={"student_id": "stu-1"}).status_code == 403


def test_teacher_generates_for_any_student_with_date(client):
    _as(Role.teacher, "tea-1")
    res = client.post("/reports/daily/generate", json={"student_id": "stu-2", "report_date": "2026-01-01"})
    assert res.status_code == 200
    assert res.json()["report_date"] == "2026-01-01" and res.json()["total_tasks"] == 0


def test_regenerate_upserts_same_row(client, db):
    _as(Role.parent, "par-1")
    first = client.post("/reports/daily/generate", json={"student_id": "stu-1"}).json()
    db.tables["tasks"][1]["completed"] = True
    second = client.post("/reports/daily/generate", json={"student_id": "stu-1"}).json()
    assert first["id"] == second["id"]
    assert second["completed_tasks"] == 2 and second["completion_rate"] == 100.0
    assert len(db.tables["daily_reports"]) == 1
