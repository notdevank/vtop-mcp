"""Typed results. Parsers return these; the CLI prints them, MCP will serialise them."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(slots=True)
class Cgpa:
    current_cgpa: float | None = None
    earned_credits: float | None = None
    credits_required: float | None = None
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

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class Event:
    title: str
    category: str = ""
    date: str = ""
    organizer: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
