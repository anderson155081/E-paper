from datetime import datetime, time, timedelta

import pytest

from elecpaper.scheduler import DEFAULT_SLOTS, TZ, Decision, Slot, State, active_slot, decide


def at(h, m, day=21):  # 2026-12-21 is a Monday
    return datetime(2026, 12, day, h, m, tzinfo=TZ)


def test_slot_change_refreshes_immediately():
    s = State(last_auto_refresh=at(6, 50), last_slot_key=active_slot(at(6, 50), DEFAULT_SLOTS)[1])
    assert decide(at(7, 0), DEFAULT_SLOTS, s) == Decision("weather", "slot_change")


def test_min_gap_blocks_second_refresh_within_hour():
    key = active_slot(at(7, 0), DEFAULT_SLOTS)[1]
    s = State(last_auto_refresh=at(7, 0), last_slot_key=key)
    assert decide(at(7, 30), DEFAULT_SLOTS, s).page is None
    assert decide(at(8, 0), DEFAULT_SLOTS, s) == Decision("weather", "interval")


def test_quiet_hours_never_auto_refresh():
    assert decide(at(23, 30), DEFAULT_SLOTS, State()).reason == "quiet"
    assert decide(at(3, 0), DEFAULT_SLOTS, State()).reason == "quiet"


def test_quiet_slot_crosses_midnight_with_one_key():
    assert active_slot(at(23, 30, 21), DEFAULT_SLOTS) == active_slot(at(3, 0, 22), DEFAULT_SLOTS)


def test_stocks_slot_weekdays_only():
    assert decide(at(13, 30, day=21), DEFAULT_SLOTS, State()).page == "stocks"
    assert decide(at(13, 30, day=26), DEFAULT_SLOTS, State()).page == "photo"  # Saturday


def test_wake_from_sleep_does_not_replay():
    s = State(last_auto_refresh=at(6, 50), last_slot_key=active_slot(at(6, 50), DEFAULT_SLOTS)[1])
    assert decide(at(14, 0), DEFAULT_SLOTS, s) == Decision("stocks", "slot_change")


def test_photo_gaps_between_slots_have_distinct_keys():
    assert active_slot(at(10, 0), DEFAULT_SLOTS)[1] != active_slot(at(16, 0), DEFAULT_SLOTS)[1]
    assert active_slot(at(10, 0), DEFAULT_SLOTS)[1] == active_slot(at(12, 0), DEFAULT_SLOTS)[1]


def test_manual_push_holds_until_next_slot():
    key = active_slot(at(10, 0), DEFAULT_SLOTS)[1]
    s = State(last_auto_refresh=at(9, 0), last_slot_key=key, manual_page="stocks",
              manual_until_slot_key=key, last_photo_change=at(7, 0))
    assert decide(at(12, 0), DEFAULT_SLOTS, s).page is None          # would rotate photo, but manual holds
    assert decide(at(13, 30), DEFAULT_SLOTS, s) == Decision("stocks", "slot_change")


def test_photo_rotates_every_two_hours():
    key = active_slot(at(10, 0), DEFAULT_SLOTS)[1]
    s = State(last_auto_refresh=at(9, 0), last_slot_key=key, last_photo_change=at(9, 0))
    assert decide(at(10, 30), DEFAULT_SLOTS, s).page is None
    assert decide(at(11, 0), DEFAULT_SLOTS, s) == Decision("photo", "photo_rotate")


def test_custom_slot_parsing():
    slots = [Slot(time(6, 0), time(6, 30), {0, 1, 2, 3, 4, 5, 6}, "weather")]
    assert decide(at(6, 10), slots, State()).page == "weather"
