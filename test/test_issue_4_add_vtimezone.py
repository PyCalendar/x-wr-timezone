"""This checks that the vtimezone information is added to the calendar.

We add this information by default on the command line but we add
it on demand in the function.
"""

from unittest.mock import patch
from zoneinfo import ZoneInfo
from icalendar import Calendar, Timezone
import pytest

from x_wr_timezone import to_standard, get_timezone_component


@pytest.mark.parametrize("tz", [[], ["--add-timezone"]])
def test_cmd_add_timezone(cal_cmd, tz):
    """Create a calendar from the timezone information."""
    cal : Calendar = cal_cmd(tz + ["single-events-DTSTART-DTEND.in.ics"])
    timezones = cal.walk("VTIMEZONE")
    assert len(timezones) == 1
    assert timezones[0].tz_name == "America/New_York"

def test_cmd_no_timezone(cal_cmd):
    """Add option to not create a calendar from the timezone information."""
    cal : Calendar = cal_cmd(["--no-timezone", "single-events-DTSTART-DTEND.in.ics"])
    timezones = cal.walk("VTIMEZONE")
    assert len(timezones) == 0


def test_timezone_is_the_only_change(calendar_pair):
    """The subcomponents should be the same but we might get a timezone more."""
    cal = calendar_pair.input.as_icalendar()
    new_cal = to_standard(cal, add_timezone_component=True)
    l = len(new_cal.subcomponents)
    assert len(cal.subcomponents) in (l, l-1)


@pytest.mark.parametrize("add_timezone", [True, False])
def test_converted_event_time(calendars, add_timezone):
    """Check that the event time is converted."""
    calendar = calendars["single-events-DTSTART-DTEND.in.ics"]
    new_calendar = to_standard(calendar.as_icalendar(), add_timezone_component=add_timezone)
    assert new_calendar.events[0].start.tzinfo == ZoneInfo("America/New_York")
    assert new_calendar.timezones == [get_timezone_component(ZoneInfo("America/New_York"))] * add_timezone
    


def test_vtimezone_components_are_cached():
    """Check that the vtimezone component is cached."""
    assert get_timezone_component(ZoneInfo("Europe/Berlin")) is get_timezone_component(ZoneInfo("Europe/Berlin"))


def test_repeated_conversion_keeps_one_timezone(calendars):
    """Processing serialized output again must not add a second VTIMEZONE (#55)."""
    cal = calendars["single-events-DTSTART-DTEND.in.ics"].as_icalendar()
    first = to_standard(cal, add_timezone_component=True).to_ical()
    second = to_standard(Calendar.from_ical(first), add_timezone_component=True)

    assert [tz["TZID"] for tz in second.timezones] == ["America/New_York"]
    assert second.to_ical() == first


@pytest.mark.parametrize("override", [None, "Europe/Berlin"])
def test_existing_timezone_skips_generation(calendars, override):
    """Look up the effective TZID before building an expensive VTIMEZONE."""
    cal = calendars["single-events-DTSTART-DTEND.in.ics"].as_icalendar()
    zone = ZoneInfo(override or "America/New_York")
    cal.add_component(Timezone.from_tzinfo(zone))

    with patch("x_wr_timezone.get_timezone_component") as generate:
        converted = to_standard(cal, timezone=override, add_timezone_component=True)
        generate.assert_not_called()
    assert converted.events[0].start.tzinfo == zone


@pytest.mark.parametrize("existing", ["America/New_York", "Europe/Berlin"])
def test_existing_timezone_does_not_prevent_event_conversion(calendars, existing):
    """Keep the supplied definition and add the requested one only if missing."""
    cal = calendars["single-events-DTSTART-DTEND.in.ics"].as_icalendar()
    supplied = Timezone.from_tzinfo(ZoneInfo(existing))
    supplied.add("X-SOURCE", "custom")
    cal.add_component(supplied)
    original = cal.to_ical()

    converted = to_standard(cal, add_timezone_component=True)

    expected = ["America/New_York"]
    if existing != "America/New_York":
        expected.append(existing)
    assert [tz["TZID"] for tz in converted.timezones] == expected
    assert converted.timezones[-1]["X-SOURCE"] == "custom"
    assert converted.events[0].start.tzinfo == ZoneInfo("America/New_York")
    assert cal.to_ical() == original
