"""Typed results. Parsers return these; the CLI prints them, MCP will serialise them."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class Cgpa:
    current_cgpa: float | None = None
    earned_credits: float | None = None
    credits_required: float | None = None
    non_graded_credits: float | None = None
    placement_note: str = ""
    raw: list[tuple[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload.pop("raw", None)
        return payload


@dataclass(slots=True)
class Course:
    code: str
    title: str
    course_type: str = ""
    attendance: float | None = None
    remark: str = ""

    @property
    def attendance_label(self) -> str:
        return "—" if self.attendance is None else f"{self.attendance:g}%"

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["attendance_label"] = self.attendance_label
        return payload


@dataclass(slots=True)
class CourseList:
    semester: str | None = None
    courses: list[Course] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "semester": self.semester,
            "courses": [course.to_dict() for course in self.courses],
        }


@dataclass(slots=True)
class Semester:
    id: str
    label: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class TimetableEntry:
    code: str
    title: str
    kind: str = ""
    credits: str = ""
    category: str = ""
    class_group: str = ""
    class_id: str = ""
    slot: str = ""
    venue: str = ""
    faculty: str = ""

    @property
    def where(self) -> str:
        return " · ".join(part for part in (self.slot, self.venue) if part)

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["where"] = self.where
        return payload


@dataclass(slots=True)
class Timetable:
    semester: str | None = None
    courses: list[TimetableEntry] = field(default_factory=list)
    dropped: list[TimetableEntry] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "semester": self.semester,
            "courses": [entry.to_dict() for entry in self.courses],
            "dropped": [entry.to_dict() for entry in self.dropped],
        }


@dataclass(slots=True)
class AttendanceRow:
    code: str
    title: str
    kind: str = ""
    class_id: str = ""
    slot: str = ""
    venue: str = ""
    faculty: str = ""
    attended: int | None = None
    total: int | None = None
    percent: float | None = None
    debar: str = ""

    @property
    def percent_label(self) -> str:
        return "—" if self.percent is None else f"{self.percent:g}%"

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["percent_label"] = self.percent_label
        return payload


@dataclass(slots=True)
class Assignment:
    course: str
    title: str
    last_date: str = ""
    uploaded: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class Event:
    title: str
    category: str = ""
    starts: str = ""
    ends: str = ""
    organizer: str = ""
    day: str = ""

    @property
    def when(self) -> str:
        if self.starts and self.ends and self.ends != self.starts:
            return f"{self.starts} → {self.ends}"
        return self.starts or self.day

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["when"] = self.when
        return payload


@dataclass(slots=True)
class MarkItem:
    title: str
    max_mark: float | None = None
    weightage_percent: float | None = None
    status: str = ""
    scored: float | None = None
    weightage_mark: float | None = None
    remark: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class CourseMarks:
    code: str
    title: str
    class_nbr: str = ""
    course_type: str = ""
    course_system: str = ""
    faculty: str = ""
    slot: str = ""
    marks: list[MarkItem] = field(default_factory=list)

    @property
    def total_weightage_mark(self) -> float:
        return sum(mark.weightage_mark or 0.0 for mark in self.marks)

    @property
    def total_weightage_percent(self) -> float:
        return sum(mark.weightage_percent or 0.0 for mark in self.marks)

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["total_weightage_mark"] = self.total_weightage_mark
        payload["total_weightage_percent"] = self.total_weightage_percent
        payload["marks"] = [mark.to_dict() for mark in self.marks]
        return payload


@dataclass(slots=True)
class CourseGrade:
    code: str
    title: str
    course_type: str = ""
    credits: float | None = None
    grade: str = ""
    exam_month: str = ""
    declared: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class GradeHistory:
    student: dict = field(default_factory=dict)
    cgpa: float | None = None
    summary: dict = field(default_factory=dict)
    courses: list[CourseGrade] = field(default_factory=list)

    @property
    def credits_earned(self) -> float:
        """VTOP's own figure when the summary table is present, else a tally."""
        reported = self.summary.get("credits_earned")
        if reported is not None:
            return float(reported)
        return sum(
            course.credits or 0.0
            for course in self.courses
            if course.grade not in {"", "-", "N", "W"}
        )

    def by_exam_month(self) -> dict[str, list[CourseGrade]]:
        grouped: dict[str, list[CourseGrade]] = {}
        for course in self.courses:
            grouped.setdefault(course.exam_month or "unknown", []).append(course)
        return grouped

    def to_dict(self) -> dict:
        return {
            "student": self.student,
            "cgpa": self.cgpa,
            "summary": self.summary,
            "credits_earned": self.credits_earned,
            "semesters": {
                month: [course.to_dict() for course in courses]
                for month, courses in self.by_exam_month().items()
            },
        }


@dataclass(slots=True)
class ExamEntry:
    exam_type: str
    class_group: str = ""
    code: str = ""
    title: str = ""
    course_type: str = ""
    class_id: str = ""
    slot: str = ""
    date: str = ""
    session: str = ""
    reporting: str = ""
    exam_time: str = ""
    venue: str = ""
    seat_location: str = ""
    seat: str = ""

    @property
    def when(self) -> str:
        return " · ".join(part for part in (self.date, self.session) if part)

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["when"] = self.when
        return payload


@dataclass(slots=True)
class Feedback:
    title: str
    category: str = ""
    status: str = ""

    @property
    def pending(self) -> bool:
        return "not completed" in self.status.lower()

    def to_dict(self) -> dict:
        payload = asdict(self)
        payload["pending"] = self.pending
        return payload
