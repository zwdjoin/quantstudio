"""M2.4.1 synthetic plan checks. No feed or database dependencies."""
import csv
from datetime import date, timedelta
from pathlib import Path
import unittest

from pfrt.datasets.exchange_calendar import (
    EffectiveDateRange, ExchangeCalendarVersion, HolidaySchedule, TemporaryClosure,
)
from pfrt.datasets.standard_model import TradingSession


def rows(filename):
    path = Path(__file__).resolve().parents[3] / "docs/research/m24" / filename
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.reader(stream))[1:]


class ExchangeCalendarTest(unittest.TestCase):
    def test_annual_register_and_every_plan_row(self):
        annual = rows("04 年度休市登记.csv")
        daily = rows("2026计划日历.csv")
        self.assertEqual(len(annual), 7)
        self.assertEqual(len(daily), 365)
        for i, market in enumerate(("XSHG", "XSHE")):
            plan = HolidaySchedule(market)
            self.assertEqual(plan.evidence_id, ("ss", "zc")[i])
            periods = plan.intervals
            self.assertEqual([(p.start, p.end) for p in periods],
                             [(r[1 + 2*i], r[2 + 2*i]) for r in annual])
            for p, row in zip(periods, annual):
                day = date.fromisoformat(p.end) + timedelta(days=1)
                while not plan.candidate(day.isoformat()):
                    day += timedelta(days=1)
                self.assertEqual(day.isoformat(), row[5])
            candidates = 0
            for offset, row in enumerate(daily):
                day = date(2026, 1, 1) + timedelta(days=offset)
                key = day.isoformat()
                self.assertEqual(row[:2], [key, str(day.isoweekday())])
                name = next((r[0] for r, p in zip(annual, periods) if key in p), "")
                self.assertEqual(row[2+i], name)
                candidate = plan.candidate(key)
                self.assertEqual(row[4+i], "候选开市" if candidate else "休市")
                candidates += candidate
            self.assertEqual(candidates, 242)

    def test_separate_effective_windows(self):
        with self.assertRaises(ValueError):
            EffectiveDateRange("2026-01-02", "2026-01-01")
        for market, other in (("XSHG", "XSHE"), ("XSHE", "XSHG")):
            plan, version = HolidaySchedule(market), ExchangeCalendarVersion(market)
            for day in ("2025-07-07", "2027-01-04"):
                with self.assertRaisesRegex(ValueError, "PLAN_OUT_OF_SCOPE"):
                    plan.candidate(day)
            self.assertTrue(plan.candidate("2026-07-03"))
            for day in ("2025-07-07", "2026-07-03", "2026-07-05", "2027-01-04"):
                with self.assertRaisesRegex(ValueError, "RULE_OUT_OF_SCOPE"):
                    version.planned_day(day, plan)
            with self.assertRaisesRegex(ValueError, "PLAN_MARKET"):
                version.planned_day("2026-07-06", HolidaySchedule(other))
            for day in ("2026-10-01", "2026-10-10"):
                self.assertFalse(version.planned_day(day, plan).sessions)
            template = version.planned_day("2026-07-06", plan)
            self.assertTrue(template.calendar_id.startswith("PLAN."))
            self.assertTrue(all(isinstance(s, TradingSession) for s in template.sessions))
            self.assertEqual([(s.start[11:16], s.end[11:16]) for s in template.sessions],
                             [("09:15", "09:25"), ("09:30", "11:30"),
                              ("13:00", "14:57"), ("14:57", "15:00")])

    def test_synthetic_intraday_closure_and_explicit_resumption(self):
        version, plan = ExchangeCalendarVersion("XSHE"), HolidaySchedule("XSHE")
        start, resume = "2026-07-06T10:00:00+08:00", "2026-07-06T02:30:00Z"
        pending = TemporaryClosure("XSHE", start, "SYN.1")
        closed = TemporaryClosure("XSHE", start, "SYN.1", resume, "SYN.2")
        self.assertFalse(version.candidate_at(start, plan, (closed,)))
        self.assertTrue(version.candidate_at(resume, plan, (closed,)))
        self.assertFalse(version.candidate_at("2026-07-07T02:00:00Z", plan, (pending,)))
        for time in ("09:26", "11:30", "15:00", "15:05"):
            self.assertFalse(version.candidate_at(f"2026-07-06T{time}:00+08:00", plan, (closed,)))
        with self.assertRaisesRegex(ValueError, "CLOSURE_MARKET"):
            version.candidate_at(start, plan, (TemporaryClosure("XSHG", start, "SYN.1"),))
        with self.assertRaisesRegex(ValueError, "RESUME_EVIDENCE"):
            TemporaryClosure("XSHE", start, "SYN.1", resume)
        with self.assertRaisesRegex(ValueError, "RESUME_ORDER"):
            TemporaryClosure("XSHE", resume, "SYN.1", start, "SYN.2")
