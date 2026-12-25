"""M2.4.1 exchange-rule templates and synthetic plans, never observed openings.

Dates are exchange-local and inclusive. The July rule's *model coverage* ends
with this plan year; that boundary is not a claim that the rule was repealed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar
from zoneinfo import ZoneInfo

from .standard_model import TradingCalendarDay, TradingSession, _date, _id, _time


@dataclass(frozen=True)
class EffectiveDateRange:
    start: str
    end: str

    def __post_init__(self) -> None:
        if _date(self.start, "START") > _date(self.end, "END"):
            raise ValueError("REVERSED_DATE_RANGE")

    def __contains__(self, day: str) -> bool:
        _date(day, "DAY")
        return self.start <= day <= self.end


# Separate transcriptions of M2.4 ss and zc. Weekends in the source intervals
# are deliberately retained, including where the two publications differ.
_PLANS = {
    "XSHG": ("ss", ("0101-0103", "0215-0223", "0404-0406", "0501-0505",
                    "0619-0621", "0925-0927", "1001-1007")),
    "XSHE": ("zc", ("0101-0102", "0216-0223", "0406-0406", "0501-0505",
                    "0619-0619", "0925-0925", "1001-1007")),
}
_RULES = {"XSHG": "M23.SSE.RULES.2026", "XSHE": "M23.SZSE.RULES.2026"}


@dataclass(frozen=True)
class HolidaySchedule:
    """Planned closures only. Candidate days are not proof of a trading day."""

    market_id: str
    coverage: ClassVar[EffectiveDateRange] = EffectiveDateRange("2026-01-01", "2026-12-31")

    def __post_init__(self) -> None:
        if self.market_id not in _PLANS:
            raise ValueError("UNKNOWN_PLAN_MARKET")

    @property
    def evidence_id(self) -> str:
        return _PLANS[self.market_id][0]

    @property
    def notice_evidence_id(self) -> str:
        """Annual notice reference; this is not evidence of actual opening."""
        return f"M210.{ 'SSE' if self.market_id == 'XSHG' else 'SZSE' }.CALENDAR.2026.NOTICE"

    @property
    def intervals(self) -> tuple[EffectiveDateRange, ...]:
        return tuple(
            EffectiveDateRange(*(f"2026-{part[:2]}-{part[2:]}" for part in pair.split("-")))
            for pair in _PLANS[self.market_id][1]
        )

    def candidate(self, day: str) -> bool:
        if day not in self.coverage:
            raise ValueError("PLAN_OUT_OF_SCOPE")
        return _date(day, "DAY").weekday() < 5 and not any(day in r for r in self.intervals)


@dataclass(frozen=True)
class TemporaryClosure:
    """Exchange-wide [start, resume) exception. Missing resumption stays closed.

    Caller supplies only notices known at its decision time. No automatic
    next-session restart, session extension or instrument-level inference.
    """

    market_id: str
    start: str
    notice_id: str
    resume: str | None = None
    resume_notice_id: str | None = None

    def __post_init__(self) -> None:
        if self.market_id not in _RULES:
            raise ValueError("UNKNOWN_CLOSURE_MARKET")
        _id(self.notice_id, "CLOSURE")
        start = _time(self.start, "CLOSURE")
        if (self.resume is None) != (self.resume_notice_id is None):
            raise ValueError("RESUME_EVIDENCE")
        if self.resume is not None:
            _id(self.resume_notice_id, "RESUME")
            if _time(self.resume, "RESUME") <= start:
                raise ValueError("RESUME_ORDER")

    def covers(self, instant: str) -> bool:
        t = _time(instant, "INSTANT")
        return _time(self.start, "CLOSURE") <= t and (
            self.resume is None or t < _time(self.resume, "RESUME")
        )


@dataclass(frozen=True)
class ExchangeCalendarVersion:
    """2026 ordinary A-share auction rule, independent of the annual plan."""

    market_id: str
    coverage: ClassVar[EffectiveDateRange] = EffectiveDateRange("2026-07-06", "2026-12-31")

    def __post_init__(self) -> None:
        if self.market_id not in _RULES:
            raise ValueError("UNKNOWN_RULE_MARKET")

    @property
    def evidence_id(self) -> str:
        return _RULES[self.market_id]

    def planned_day(self, day: str, plan: HolidaySchedule) -> TradingCalendarDay:
        """Return a PLAN-tagged template before any ad hoc closure or suspension."""
        if plan.market_id != self.market_id:
            raise ValueError("PLAN_MARKET_MISMATCH")
        if day not in self.coverage:
            raise ValueError("RULE_OUT_OF_SCOPE")
        sessions = ()
        if plan.candidate(day):
            sessions = tuple(
                TradingSession(f"{day}T{a}:00+08:00", f"{day}T{b}:00+08:00",
                               "Asia/Shanghai", label)
                for a, b, label in (
                    ("09:15", "09:25", "OPEN"),
                    ("09:30", "11:30", "AM"),
                    ("13:00", "14:57", "PM"),
                    ("14:57", "15:00", "CLOSE"),
                )
            )
        return TradingCalendarDay(f"PLAN.{self.evidence_id}.{plan.evidence_id}", self.market_id,
                                  day, bool(sessions), sessions)

    def candidate_at(self, instant: str, plan: HolidaySchedule,
                     closures: tuple[TemporaryClosure, ...]) -> bool:
        """Half-open interval convention for simulation, never a fill guarantee."""
        closures = tuple(closures)

        t = _time(instant, "INSTANT")
        day = t.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat()
        template = self.planned_day(day, plan)
        if any(c.market_id != self.market_id for c in closures):
            raise ValueError("CLOSURE_MARKET_MISMATCH")
        if any(c.covers(instant) for c in closures):
            return False
        return any(_time(s.start, "START") <= t < _time(s.end, "END") for s in template.sessions)
