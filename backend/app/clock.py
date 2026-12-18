"""Single source for the current UTC time."""
from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return UTC without tzinfo, matching the timestamp columns.

    The columns have no time zone. PostgreSQL would convert an aware value to the
    session's time zone before storing it, so tzinfo is dropped here, after
    reading an aware clock.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
