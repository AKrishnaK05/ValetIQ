"""Feature contract shared by research replay and tenant-scoped demand serving."""
from datetime import timedelta, timezone

SCHEMA_VERSION = "pit-1"
HORIZONS = (30, 60, 120)
DEMAND_FEATURES = ("utc_hour", "utc_weekday", "recent_hour", "previous_day", "previous_week")


def utc(value):
    if value.utcoffset() is None:
        raise ValueError("A timezone-aware timestamp is required")
    return value.astimezone(timezone.utc)


def interval_count(events, start, end, *, known_at):
    """Events are (occurrence, availability) for one entity. Count (start, end]."""
    return sum(start < occurred <= end and available <= known_at for occurred, available in events)


def demand_features(origin, events):
    origin = utc(origin)
    values = {"utc_hour": origin.hour, "utc_weekday": origin.weekday()}
    for feature, days in (("recent_hour", 0), ("previous_day", 1), ("previous_week", 7)):
        end = origin - timedelta(days=days)
        values[feature] = interval_count(events, end-timedelta(hours=1), end, known_at=origin)
    return values


def demand_label(origin, minutes, events, observed_until, available_until):
    end = origin + timedelta(minutes=minutes)
    if end >= observed_until:
        return None
    return interval_count(events, origin, end, known_at=available_until)


def temporal_partition(origin, label_end, training_end, validation_end, observation_end):
    for name, boundary in (("train", training_end), ("validation", validation_end), ("test", observation_end)):
        if origin < boundary:
            return name if label_end < boundary else None
    return None


def parked_label(origin, requested, minutes, observed_until):
    end = origin + timedelta(minutes=minutes)
    if end >= observed_until or (requested is not None and requested <= origin):
        return None
    return int(requested is not None and requested <= end)
