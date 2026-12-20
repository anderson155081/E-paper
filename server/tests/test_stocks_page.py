from datetime import datetime

import pytest

from elecpaper.frames import TZ
from elecpaper.pages.stocks import build, build_context
from elecpaper.sources.models import Quote

NOW = datetime(2026, 12, 21, 13, 30, tzinfo=TZ)


def quotes():
    return [Quote("tw", "2330", "台積電", 1000, 10, 1.0, "TWD", NOW),
            Quote("us", "AAPL", "AAPL", 200, -2, -1.0, "USD", NOW),
            Quote("crypto", "BTC", "比特幣", 100000, 1000, 1.0, "USD", NOW)]


def test_context_colors_and_totals():
    ctx = build_context(quotes(), {("tw", "2330"): 1000, ("us", "AAPL"): 10, ("crypto", "BTC"): 0.1}, 32.0, False, NOW)
    assert [r["color"] for r in ctx["rows"]] == ["red", "green", "red"]
    assert ctx["total_value_twd"] == pytest.approx(1000 * 1000 + 200 * 10 * 32 + 100000 * 0.1 * 32)
    assert ctx["total_today_pl_twd"] == pytest.approx(10 * 1000 + (-2) * 10 * 32 + 1000 * 0.1 * 32)
    assert ctx["fx_missing"] is False


def test_context_without_fx_excludes_usd():
    ctx = build_context(quotes(), {("tw", "2330"): 1000, ("us", "AAPL"): 10}, None, False, NOW)
    assert ctx["total_value_twd"] == pytest.approx(1_000_000)
    assert ctx["fx_missing"] is True


def test_zero_quantity_row_has_no_value():
    ctx = build_context(quotes(), {}, 32.0, False, NOW)
    assert ctx["rows"][0]["value_twd"] is None and ctx["rows"][0]["today_pl_twd"] is None
    assert ctx["total_value_twd"] == 0


def test_unchanged_is_black():
    q = [Quote("tw", "0050", "元大台灣50", 90, 0, 0, "TWD", NOW)]
    assert build_context(q, {}, 32.0, False, NOW)["rows"][0]["color"] == "black"


async def test_build_stocks_page(renderer):
    ctx = build_context(quotes(), {("tw", "2330"): 1000}, 32.0, True, NOW)
    idx = await build(renderer, ctx, "portrait")
    assert idx.shape == (1600, 1200)


async def test_build_stocks_page_empty(renderer):
    idx = await build(renderer, build_context([], {}, None, True, NOW), "landscape")
    assert idx.shape == (1600, 1200)


def _many(n):
    return [Quote("tw", f"{2300 + i}", f"股票{i}", 100 + i, 1, 1.0, "TWD", NOW) for i in range(n)]


def test_many_symbols_use_card_grid(renderer):
    html = renderer.env.get_template("stocks.html").render(
        **build_context(_many(11), {}, 32.0, False, NOW), colors={}, fonts_url="", width=1200, height=1600, landscape=False)
    assert 'class="rows grid' in html
    assert html.count('class="card') == 11


def test_few_symbols_use_list(renderer):
    html = renderer.env.get_template("stocks.html").render(
        **build_context(_many(4), {}, 32.0, False, NOW), colors={}, fonts_url="", width=1200, height=1600, landscape=False)
    assert 'class="rows grid' not in html


def test_tw_price_two_decimals(renderer):
    html = renderer.env.get_template("stocks.html").render(
        **build_context([Quote("tw", "3680", "家登", 377, 0, 0, "TWD", NOW)], {}, 32.0, False, NOW),
        colors={}, fonts_url="", width=1200, height=1600, landscape=False)
    assert "377.00" in html
