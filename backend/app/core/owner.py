"""Single-process workspace accounts. Sessions die on restart."""
from collections import deque
from secrets import token_urlsafe
from time import monotonic
from urllib.parse import urlsplit

from fastapi import Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .security import verify_password

COOKIE = "__Host-scoutboard"
LIFETIME = 8 * 3600
LOGIN = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sign in · Scoutboard</title><style>
body{background:#f8f6ef;color:#20241f;margin:14vh auto;padding:24px;max-width:400px;font:16px Arial}
h1{font:46px Georgia;border-top:2px solid;padding-top:22px}input,button{box-sizing:border-box;width:100%;padding:14px;margin:10px 0;font:inherit}
button{background:#20241f;color:white;border:0;cursor:pointer}small{color:#b9371b;letter-spacing:2px}
</style><small>SCOUTBOARD / PRIVATE WORKSPACE</small><h1>Sign in</h1>
<form method="post" action="/signin"><label>Account<input name="account" value="owner" required autocomplete="username"></label><label>Password<input type="password" name="password"
required autocomplete="current-password"></label><button>Open research desk</button></form></html>"""


def protect(app, settings):
    accounts = {"owner": settings.OWNER_PASSWORD_HASH, **settings.WORKSPACE_ACCOUNTS}
    sessions = {}
    attempts = deque()
    host = urlsplit(settings.PUBLIC_ORIGIN).netloc

    @app.middleware("http")
    async def gate(request: Request, call_next):
        path = request.url.path
        if path == "/api/health" and request.method == "GET":
            return await call_next(request)
        if request.headers.get("host") != host:
            return JSONResponse({"detail": "Invalid host"}, 400)
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("origin") != settings.PUBLIC_ORIGIN:
                return JSONResponse({"detail": "Same-origin request required"}, 403)
            size = request.headers.get("content-length", "")
            limit = 4096 if path == "/signin" else 11 * 1024 * 1024
            if not size.isdecimal() or len(size) > 9 or int(size) > limit:
                return JSONResponse({"detail": "Bounded request required"}, 413)
        token = request.cookies.get(COOKIE)
        expires, account = sessions.get(token, (0, None))
        if path != "/signin" and not (path == "/" and request.method == "GET") and expires <= monotonic():
            if path.startswith("/api/"):
                return JSONResponse({"detail": "Sign in required"}, 401)
            return RedirectResponse("/signin", status_code=303)
        if request.headers.get("x-workspace", account) != account:
            return JSONResponse({"detail": "Account changed. Reload this page."}, 409)
        request.state.workspace = account
        response = await call_next(request)
        response.headers.update({
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "same-origin",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            "Strict-Transport-Security": "max-age=31536000",
            "Cache-Control": "private, no-store",
        })
        return response

    @app.get("/signin")
    async def sign_in():
        return HTMLResponse(LOGIN)

    @app.post("/signin")
    async def enter(request: Request, password: str = Form(...), account: str = Form("owner")):
        now = monotonic()
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 10:
            return HTMLResponse("Too many attempts. Try again in a minute.", 429,
                                headers={"Retry-After": "60"})
        attempts.append(now)
        if len(password.encode()) > 72 or not await run_in_threadpool(
            verify_password, password, accounts.get(account, settings.OWNER_PASSWORD_HASH)
        ) or account not in accounts:
            return HTMLResponse(LOGIN.replace("<h1>Sign in</h1>", "<h1>Sign in</h1>Incorrect account or password."), 401)
        for key in list(sessions):
            if sessions[key][0] <= now:
                del sessions[key]
        prior = [key for key, (_, name) in sessions.items() if name == account]
        if len(prior) >= 8:
            del sessions[prior[0]]
        sessions.pop(request.cookies.get(COOKIE), None)
        token = token_urlsafe(32)
        sessions[token] = (now + LIFETIME, account)
        response = RedirectResponse("/desk.html", status_code=303)
        response.set_cookie(COOKIE, token, secure=True, httponly=True,
                            samesite="strict", max_age=LIFETIME)
        return response

    @app.post("/signout")
    async def leave(request: Request):
        sessions.pop(request.cookies.get(COOKIE), None)
        response = RedirectResponse("/signin", status_code=303)
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
        return response
