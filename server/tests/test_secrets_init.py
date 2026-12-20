from elecpaper.secrets_init import ensure

KEYS = ("APP_PASSWORD", "DEVICE_TOKEN", "SESSION_SECRET")


def read(p):
    return dict(l.split("=", 1) for l in p.read_text().splitlines() if "=" in l)


def test_generates_missing(tmp_path):
    p = tmp_path / ".env"
    new = ensure(p)
    env = read(p)
    assert set(new) == set(KEYS)
    assert all(len(env[k]) >= 24 for k in KEYS)


def test_keeps_existing_and_other_lines(tmp_path):
    p = tmp_path / ".env"
    p.write_text("CWA_API_KEY=abc\nAPP_PASSWORD=mypassword123\n")
    new = ensure(p)
    env = read(p)
    assert env["CWA_API_KEY"] == "abc" and env["APP_PASSWORD"] == "mypassword123"
    assert "APP_PASSWORD" not in new


def test_reuse_values(tmp_path):
    p = tmp_path / ".env"
    ensure(p, reuse={"DEVICE_TOKEN": "x" * 24})
    assert read(p)["DEVICE_TOKEN"] == "x" * 24


def test_idempotent(tmp_path):
    p = tmp_path / ".env"
    ensure(p)
    assert ensure(p) == {}
