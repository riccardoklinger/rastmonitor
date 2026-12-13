"""Interpret DATEX II roadwork validity without assuming continuous activity."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

NS = "http://datex2.eu/schema/2/2_0"
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
GERMANY = ZoneInfo("Europe/Berlin")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)


class UnsupportedValidity(ValueError):
    """The source validity cannot be interpreted reliably."""


def _tag(name):
    return f"{{{NS}}}{name}"


def _datetime(value):
    if not value:
        raise UnsupportedValidity("Missing date and time")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise UnsupportedValidity(f"Invalid date and time: {value}") from exc
    if result.utcoffset() is None:
        raise UnsupportedValidity(f"Date and time has no timezone: {value}")
    return result


def _time(value):
    if not value:
        raise UnsupportedValidity("Missing recurring time")
    try:
        result = time.fromisoformat(value)
    except ValueError as exc:
        raise UnsupportedValidity(f"Invalid recurring time: {value}") from exc
    if result.tzinfo is not None:
        raise UnsupportedValidity("Timezone-qualified recurring times are not supported")
    return result


def _check_children(element, allowed):
    for child in element:
        if child.tag not in {_tag(name) for name in allowed}:
            raise UnsupportedValidity(f"Unsupported validity element: {child.tag}")


def _compile_period(period):
    _check_children(period, {
        "startOfPeriod", "endOfPeriod", "periodName",
        "recurringTimePeriodOfDay", "recurringDayWeekMonthPeriod",
    })
    start = period.findtext(_tag("startOfPeriod"))
    end = period.findtext(_tag("endOfPeriod"))
    if start:
        _datetime(start)
    if end:
        _datetime(end)
    times = []
    for recurring in period.findall(_tag("recurringTimePeriodOfDay")):
        if recurring.get(XSI_TYPE, "").split(":")[-1] != "TimePeriodByHour":
            raise UnsupportedValidity("Unsupported recurring time type")
        _check_children(recurring, {"startTimeOfPeriod", "endTimeOfPeriod"})
        first = recurring.findtext(_tag("startTimeOfPeriod"))
        last = recurring.findtext(_tag("endTimeOfPeriod"))
        if _time(first) == _time(last):
            raise UnsupportedValidity("Recurring period has identical start and end")
        times.append([first, last])
    calendars = []
    for day in period.findall(_tag("recurringDayWeekMonthPeriod")):
        _check_children(day, {"applicableDay", "applicableWeek", "applicableMonth"})
        selected_days = [item.text for item in day.findall(_tag("applicableDay"))]
        selected_weeks = [item.text for item in day.findall(_tag("applicableWeek"))]
        selected_months = [item.text for item in day.findall(_tag("applicableMonth"))]
        if selected_weeks:
            raise UnsupportedValidity("Recurring weeks of the month are not supported")
        if not set(selected_days) <= set(WEEKDAYS) or not set(selected_months) <= set(MONTHS):
            raise UnsupportedValidity("Unsupported recurring day or month")
        calendars.append({"days": selected_days, "months": selected_months})
    return {"start": start, "end": end, "times": times, "calendars": calendars}


def compile_validity(validity):
    """Convert supported DATEX validity into a validated JSON-serializable schedule."""
    if validity is None:
        raise UnsupportedValidity("Missing validity")
    _check_children(validity, {"validityStatus", "overrunning", "validityTimeSpecification"})
    status = validity.findtext(_tag("validityStatus"))
    if status not in {"active", "suspended", "definedByValidityTimeSpec"}:
        raise UnsupportedValidity(f"Unsupported validity status: {status}")
    if status != "definedByValidityTimeSpec":
        return {"status": status}
    spec = validity.find(_tag("validityTimeSpecification"))
    if spec is None:
        raise UnsupportedValidity("Missing validity time specification")
    _check_children(spec, {"overallStartTime", "overallEndTime", "validPeriod", "exceptionPeriod"})
    start = spec.findtext(_tag("overallStartTime"))
    end = spec.findtext(_tag("overallEndTime"))
    _datetime(start)
    if end:
        _datetime(end)
    return {
        "status": status,
        "start": start,
        "end": end,
        "valid": [_compile_period(period) for period in spec.findall(_tag("validPeriod"))],
        "exceptions": [_compile_period(period) for period in spec.findall(_tag("exceptionPeriod"))],
    }


def _period(period, instant):
    _check_children(period, {
        "startOfPeriod", "endOfPeriod", "periodName",
        "recurringTimePeriodOfDay", "recurringDayWeekMonthPeriod",
    })
    start = period.findtext(_tag("startOfPeriod"))
    end = period.findtext(_tag("endOfPeriod"))
    if start and instant < _datetime(start):
        return False
    if end and instant >= _datetime(end):
        return False

    local = instant.astimezone(GERMANY)
    times = period.findall(_tag("recurringTimePeriodOfDay"))
    days = period.findall(_tag("recurringDayWeekMonthPeriod"))
    anchors = []
    if not times:
        anchors.append(local.date())
    for recurring in times:
        if recurring.get(XSI_TYPE, "").split(":")[-1] != "TimePeriodByHour":
            raise UnsupportedValidity("Unsupported recurring time type")
        _check_children(recurring, {"startTimeOfPeriod", "endTimeOfPeriod"})
        first = _time(recurring.findtext(_tag("startTimeOfPeriod")))
        last = _time(recurring.findtext(_tag("endTimeOfPeriod")))
        current = local.time().replace(tzinfo=None)
        if first == last:
            raise UnsupportedValidity("Recurring period has identical start and end")
        if first < last and first <= current < last:
            anchors.append(local.date())
        elif first > last:
            if current >= first:
                anchors.append(local.date())
            elif current < last:
                anchors.append(local.date() - timedelta(days=1))
    if not days:
        return bool(anchors)
    for day in days:
        _check_children(day, {"applicableDay", "applicableWeek", "applicableMonth"})
        selected_days = {item.text for item in day.findall(_tag("applicableDay"))}
        selected_weeks = {item.text for item in day.findall(_tag("applicableWeek"))}
        selected_months = {item.text for item in day.findall(_tag("applicableMonth"))}
        if selected_weeks:
            raise UnsupportedValidity("Recurring weeks of the month are not supported")
        if not selected_days <= set(WEEKDAYS) or not selected_months <= set(MONTHS):
            raise UnsupportedValidity("Unsupported recurring day, week or month")
        for date in anchors:
            if (not selected_days or WEEKDAYS[date.weekday()] in selected_days) and (
                not selected_months or MONTHS[date.month - 1] in selected_months
            ):
                return True
    return False


def is_active(validity, instant):
    """Evaluate an XML validity element at a timezone-aware instant.

    Unsupported schedule extensions raise instead of being treated as active.
    """
    if instant.utcoffset() is None:
        raise ValueError("Instant must have a timezone")
    if validity is None:
        raise UnsupportedValidity("Missing validity")
    _check_children(validity, {"validityStatus", "overrunning", "validityTimeSpecification"})
    status = validity.findtext(_tag("validityStatus"))
    if status == "active":
        return True
    if status == "suspended":
        return False
    if status != "definedByValidityTimeSpec":
        raise UnsupportedValidity(f"Unsupported validity status: {status}")
    specification = validity.find(_tag("validityTimeSpecification"))
    if specification is None:
        raise UnsupportedValidity("Missing validity time specification")
    _check_children(specification, {"overallStartTime", "overallEndTime", "validPeriod", "exceptionPeriod"})
    start = _datetime(specification.findtext(_tag("overallStartTime")))
    end_text = specification.findtext(_tag("overallEndTime"))
    end = _datetime(end_text) if end_text else None
    if instant < start or (end and instant >= end):
        return False
    valid_periods = specification.findall(_tag("validPeriod"))
    exceptions = specification.findall(_tag("exceptionPeriod"))
    valid = not valid_periods or any(_period(period, instant) for period in valid_periods)
    return valid and not any(_period(period, instant) for period in exceptions)
