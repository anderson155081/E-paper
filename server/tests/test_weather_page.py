from datetime import datetime

from elecpaper.frames import TZ
from elecpaper.pages import weather as page

NOW = datetime(2026, 12, 21, 7, 0, tzinfo=TZ)


def test_icon_mapping():
    assert page.icon_for("晴") == "sun"
    assert page.icon_for("多雲時晴") == "partly"
    assert page.icon_for("陰短暫雨") == "rain"
    assert page.icon_for("午後雷陣雨") == "storm"
    assert page.icon_for("陰") == "cloud"


async def test_build_without_data_does_not_raise(renderer):
    assert (await page.build(renderer, None, None, NOW, "portrait")).shape == (1600, 1200)


async def test_build_with_sample_both_orientations(renderer):
    w, s = page.sample(NOW)
    for o in ("portrait", "landscape"):
        assert (await page.build(renderer, w, s, NOW, o)).shape == (1600, 1200)


def test_template_has_details_and_no_aqi(renderer):
    w, s = page.sample(NOW)
    html = renderer.env.get_template("weather.html").render(
        **page.context(w, s, NOW, "portrait", updated=NOW, stale=False), colors={}, fonts_url="", width=1200, height=1600)
    for text in ("體感", "濕度", "東北風", "紫外線", "未來 24 小時", "一週"):
        assert text in html
    assert "空氣品質" not in html
