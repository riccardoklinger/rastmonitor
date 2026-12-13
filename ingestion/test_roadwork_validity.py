import unittest
from datetime import datetime
from xml.etree import ElementTree

from roadwork_validity import NS, UnsupportedValidity, is_active


def validity(inner, status="definedByValidityTimeSpec"):
    return ElementTree.fromstring(f"""
      <validity xmlns="{NS}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
        <validityStatus>{status}</validityStatus>
        <validityTimeSpecification>
          <overallStartTime>2026-03-01T00:00:00+01:00</overallStartTime>
          <overallEndTime>2026-05-01T00:00:00+02:00</overallEndTime>
          {inner}
        </validityTimeSpecification>
      </validity>
    """)


def at(value):
    return datetime.fromisoformat(value)


class RoadworkValidityTest(unittest.TestCase):
    def test_bounding_interval_and_explicit_status(self):
        source = validity("")
        self.assertTrue(is_active(source, at("2026-04-13T10:00:00+02:00")))
        self.assertFalse(is_active(source, at("2026-05-01T00:00:00+02:00")))
        self.assertTrue(is_active(validity("", "active"), at("2027-01-01T00:00:00+01:00")))
        self.assertFalse(is_active(validity("", "suspended"), at("2026-04-13T10:00:00+02:00")))

    def test_recurring_valid_period_and_exception(self):
        source = validity("""
          <validPeriod>
            <startOfPeriod>2026-04-13T00:00:00+02:00</startOfPeriod>
            <endOfPeriod>2026-04-18T00:00:00+02:00</endOfPeriod>
            <recurringTimePeriodOfDay xsi:type="TimePeriodByHour">
              <startTimeOfPeriod>08:00:00</startTimeOfPeriod>
              <endTimeOfPeriod>18:00:00</endTimeOfPeriod>
            </recurringTimePeriodOfDay>
            <recurringDayWeekMonthPeriod><applicableDay>monday</applicableDay></recurringDayWeekMonthPeriod>
          </validPeriod>
          <exceptionPeriod>
            <startOfPeriod>2026-04-13T12:00:00+02:00</startOfPeriod>
            <endOfPeriod>2026-04-13T13:00:00+02:00</endOfPeriod>
          </exceptionPeriod>
        """)
        self.assertTrue(is_active(source, at("2026-04-13T09:00:00+02:00")))
        self.assertFalse(is_active(source, at("2026-04-13T12:30:00+02:00")))
        self.assertFalse(is_active(source, at("2026-04-13T19:00:00+02:00")))
        self.assertFalse(is_active(source, at("2026-04-14T09:00:00+02:00")))

    def test_overnight_window_uses_start_day(self):
        source = validity("""
          <validPeriod>
            <recurringTimePeriodOfDay xsi:type="TimePeriodByHour">
              <startTimeOfPeriod>22:00:00</startTimeOfPeriod>
              <endTimeOfPeriod>05:00:00</endTimeOfPeriod>
            </recurringTimePeriodOfDay>
            <recurringDayWeekMonthPeriod><applicableDay>monday</applicableDay></recurringDayWeekMonthPeriod>
          </validPeriod>
        """)
        self.assertTrue(is_active(source, at("2026-04-13T22:30:00+02:00")))
        self.assertTrue(is_active(source, at("2026-04-14T04:30:00+02:00")))
        self.assertFalse(is_active(source, at("2026-04-14T05:00:00+02:00")))
        self.assertFalse(is_active(source, at("2026-04-14T22:30:00+02:00")))

    def test_unsupported_schedules_are_not_assumed_active(self):
        source = validity("""
          <validPeriod>
            <recurringDayWeekMonthPeriod><applicableWeek>firstWeekOfMonth</applicableWeek></recurringDayWeekMonthPeriod>
          </validPeriod>
        """)
        with self.assertRaises(UnsupportedValidity):
            is_active(source, at("2026-04-13T10:00:00+02:00"))


if __name__ == "__main__":
    unittest.main()
