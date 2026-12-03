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
