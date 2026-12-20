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
              manual_until_slot_key=key, manual_at=at(10, 0), last_photo_change=at(7, 0))
    # setting "到下一個時段" (manual_hold=None): would rotate photo, but manual holds
    # still showing the pushed stocks page (refreshing its numbers), not rotating photos
    assert decide(at(12, 0), DEFAULT_SLOTS, s, manual_hold=None) == Decision("stocks", "manual_refresh")
    assert decide(at(13, 30), DEFAULT_SLOTS, s, manual_hold=None) == Decision("stocks", "slot_change")


def test_photo_rotates_every_two_hours():
    key = active_slot(at(10, 0), DEFAULT_SLOTS)[1]
    s = State(last_auto_refresh=at(9, 0), last_slot_key=key, last_photo_change=at(9, 0))
    assert decide(at(10, 30), DEFAULT_SLOTS, s).page is None
    assert decide(at(11, 0), DEFAULT_SLOTS, s) == Decision("photo", "photo_rotate")


def test_custom_slot_parsing():
    slots = [Slot(time(6, 0), time(6, 30), {0, 1, 2, 3, 4, 5, 6}, "weather")]
    assert decide(at(6, 10), slots, State()).page == "weather"


# ---- manual push hold expires after a while (default 1 hour) ----

def _held(at_h, at_m, day=20):  # 2026-12-20 is a Sunday: one long photo slot 09:00–23:00
    key = active_slot(at(at_h, at_m, day), DEFAULT_SLOTS)[1]
    return State(last_auto_refresh=at(14, 0, day), last_slot_key=key, manual_page="stocks",
                 manual_until_slot_key=key, manual_at=at(at_h, at_m, day), last_photo_change=at(15, 0, day))


def test_manual_hold_expires_after_an_hour():
    s = _held(17, 12)
    assert decide(at(17, 50, 20), DEFAULT_SLOTS, s, manual_hold=timedelta(hours=1)).page is None
    assert decide(at(18, 13, 20), DEFAULT_SLOTS, s, manual_hold=timedelta(hours=1)) == Decision("photo", "photo_rotate")


def test_manual_hold_until_next_slot_when_disabled():
    s = _held(17, 12)
    assert decide(at(22, 0, 20), DEFAULT_SLOTS, s, manual_hold=None) == Decision("stocks", "manual_refresh")


def test_slot_change_still_ends_hold_early():
    s = _held(8, 50, day=21)   # Monday, inside weather slot 07–09
    assert decide(at(9, 0, 21), DEFAULT_SLOTS, s, manual_hold=timedelta(hours=1)) == Decision("photo", "slot_change")


def test_legacy_hold_without_timestamp_is_released():
    s = _held(17, 12)
    s.manual_at = None            # state saved by the previous version
    assert decide(at(18, 15, 20), DEFAULT_SLOTS, s, manual_hold=timedelta(hours=1)).page == "photo"


# ---- manually pushed info pages keep their numbers fresh while held ----

def _pushed(page, h, m, day=20):
    key = active_slot(at(h, m, day), DEFAULT_SLOTS)[1]
    return State(last_auto_refresh=at(14, 0, day), last_slot_key=key, manual_page=page,
                 manual_until_slot_key=key, manual_at=at(h, m, day), last_photo_change=at(15, 0, day))


def test_pushed_stocks_refresh_every_min_gap_while_held():
    s = _pushed("stocks", 16, 0)
    kw = dict(min_gap=timedelta(minutes=30), manual_hold=timedelta(hours=1))
    assert decide(at(16, 20, 20), DEFAULT_SLOTS, s, **kw).page is None
    assert decide(at(16, 31, 20), DEFAULT_SLOTS, s, **kw) == Decision("stocks", "manual_refresh")
    s.last_auto_refresh = at(16, 31, 20)
    assert decide(at(16, 45, 20), DEFAULT_SLOTS, s, **kw).page is None
    assert decide(at(17, 1, 20), DEFAULT_SLOTS, s, **kw) == Decision("photo", "photo_rotate")   # hold over


def test_pushed_photo_stays_put_while_held():
    s = _pushed("photo", 16, 0)
    assert decide(at(16, 45, 20), DEFAULT_SLOTS, s, min_gap=timedelta(minutes=30),
                  manual_hold=timedelta(hours=1)).page is None


async def test_runner_keeps_hold_through_manual_refresh(app, renderer, settings):
    from datetime import datetime
    from elecpaper.scheduler import Runner, _load_state
    from elecpaper import db as _db
    r = Runner(app.state.conn, app.state.store, renderer, settings, fetch=False)
    _db.set_setting(app.state.conn, "display", {"min_gap_minutes": 30, "manual_hold_minutes": 60})
    await r.push("weather", now=at(16, 0, 20))
    d = await r.tick(at(16, 31, 20))
    assert d == Decision("weather", "manual_refresh")
    st = _load_state(app.state.conn)
    assert st.manual_page == "weather" and app.state.store.current().page == "weather"


def test_no_slots_hold_until_next_slot_ends_at_midnight():
    key = active_slot(at(16, 0, 20), [])[1]
    s = State(last_auto_refresh=at(16, 0, 20), last_slot_key=key, manual_page="stocks",
              manual_until_slot_key=key, manual_at=at(16, 0, 20), last_photo_change=at(15, 0, 20))
    assert active_slot(at(23, 59, 20), [])[1] == key
    assert decide(at(0, 1, 21), [], s, manual_hold=None) == Decision("photo", "slot_change")
