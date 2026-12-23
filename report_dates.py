"""CRM business dates. Date-only columns are local, timestamp columns are instants."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
import logging

DUBAI = timezone(timedelta(hours=4), 'Asia/Dubai')
logger = logging.getLogger('alsaeb.reports')


def dubai_today() -> date:
    return datetime.now(DUBAI).date()


def dubai_time(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime.combine(value, time.min, DUBAI)
    try:
        instant = value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
    except ValueError:
        logger.warning('Invalid date in CRM report')
        return None
    if instant.tzinfo is None:
        # Older CRM writes saved UTC timestamps without an offset.
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(DUBAI)


def dubai_date(value) -> date | None:
    stamp = dubai_time(value)
    return stamp.date() if stamp else None


@dataclass(frozen=True)
class ReportPeriod:
    start: date
    end: date

    @property
    def start_utc(self):
        return datetime.combine(self.start, time.min, DUBAI).astimezone(timezone.utc).isoformat()

    @property
    def stop_utc(self):
        stop = self.end + timedelta(days=1)
        return datetime.combine(stop, time.min, DUBAI).astimezone(timezone.utc).isoformat()

    def contains(self, value):
        day = dubai_date(value)
        return day is not None and self.start <= day <= self.end

    def fields(self):
        return {'period_start': self.start.isoformat(), 'period_end': self.end.isoformat(),
                'period_days': (self.end - self.start).days + 1}


def report_period(days: int, *, end: date | None = None) -> ReportPeriod:
    end = end or dubai_today()
    return ReportPeriod(end - timedelta(days=max(1, days) - 1), end)
