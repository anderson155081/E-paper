"""Phone-app login (signed cookie) and board authentication (bearer token)."""
import hashlib
import hmac
import time
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

COOKIE = "ep_session"
SESSION_SECONDS = 90 * 24 * 3600

router = APIRouter(prefix="/api/app")


def _mac(secret: str, payload: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def sign_session(secret: str, expires: int) -> str:
    return f"{expires}.{_mac(secret, str(expires))}"


def verify_session(secret: str, token: str | None, now: int) -> bool:
    if not token or token.count(".") != 1:
        return False
    exp, sig = token.split(".")
    if not exp.isdigit() or not hmac.compare_digest(sig, _mac(secret, exp)):
        return False
    return int(exp) > now


class LoginLimiter:
    """In-memory: an IP with max_fail failures inside `window` seconds is blocked until they age out."""

    def __init__(self, max_fail: int = 5, window: int = 600):
        self.max_fail, self.window = max_fail, window
        self._fails: dict[str, list[float]] = defaultdict(list)

    def _recent(self, ip: str, now: float) -> list[float]:
        self._fails[ip] = [t for t in self._fails[ip] if now - t < self.window]
        return self._fails[ip]

    def blocked(self, ip: str, now: float) -> bool:
        return len(self._recent(ip, now)) >= self.max_fail

    def fail(self, ip: str, now: float) -> None:
        self._recent(ip, now).append(now)

    def reset(self, ip: str) -> None:
        self._fails.pop(ip, None)


def require_app(request: Request) -> None:
    secret = request.app.state.settings.session_secret
    if not verify_session(secret, request.cookies.get(COOKIE), int(time.time())):
        raise HTTPException(401, "請先登入")


def require_device(request: Request) -> None:
    want = f"Bearer {request.app.state.settings.device_token}"
    got = request.headers.get("authorization", "")
    if not hmac.compare_digest(got.encode(), want.encode()):
        raise HTTPException(401, "裝置金鑰錯誤")


class Login(BaseModel):
    password: str


@router.post("/login", status_code=204)
def login(request: Request, response: Response, body: Login) -> None:
    ip = request.client.host if request.client else "?"
    limiter: LoginLimiter = request.app.state.login_limiter
    now = time.time()
    if limiter.blocked(ip, now):
        raise HTTPException(429, "嘗試太多次，請 10 分鐘後再試")
    want = request.app.state.settings.app_password
    if not hmac.compare_digest(body.password.encode(), want.encode()):
        limiter.fail(ip, now)
        raise HTTPException(401, "密碼不對")
    limiter.reset(ip)
    response.set_cookie(COOKIE, sign_session(request.app.state.settings.session_secret, int(now) + SESSION_SECONDS),
                        max_age=SESSION_SECONDS, httponly=True, samesite="lax", path="/",
                        secure=request.url.scheme == "https")


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")
