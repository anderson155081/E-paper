"""Fill in missing login secrets in a .env file.  python -m elecpaper.secrets_init .env"""
import secrets
import sys
from pathlib import Path

GENERATORS = {
    "APP_PASSWORD": lambda: secrets.token_urlsafe(18),
    "DEVICE_TOKEN": lambda: secrets.token_urlsafe(18),
    "SESSION_SECRET": lambda: secrets.token_urlsafe(32),
}


def ensure(env_path: Path, reuse: dict[str, str] | None = None) -> dict[str, str]:
    """Add any missing secret (taking `reuse` values first); keep every existing line. Returns what was added."""
    env_path = Path(env_path)
    lines = env_path.read_text().splitlines() if env_path.exists() else []
    present = {l.split("=", 1)[0].strip(): l.split("=", 1)[1].strip()
               for l in lines if "=" in l and not l.lstrip().startswith("#")}
    added = {}
    for key, gen in GENERATORS.items():
        if present.get(key):
            continue
        value = (reuse or {}).get(key) or gen()
        lines = [l for l in lines if not l.startswith(f"{key}=")]
        lines.append(f"{key}={value}")
        added[key] = value
    if added:
        env_path.write_text("\n".join(lines) + "\n")
        env_path.chmod(0o600)
    return added


def main() -> None:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else ".env")
    added = ensure(path)
    if "APP_PASSWORD" in added or "DEVICE_TOKEN" in added:
        print("已產生登入資訊（也存在 .env 裡）：")
        for k in ("APP_PASSWORD", "DEVICE_TOKEN"):
            if k in added:
                label = "手機 app 密碼" if k == "APP_PASSWORD" else "板子裝置金鑰（填進 secrets.h 的 DEVICE_TOKEN）"
                print(f"  {label}： {added[k]}")


if __name__ == "__main__":
    main()
