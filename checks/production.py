"""Run with python -m checks.production after npm run build."""
import os
import secrets
import tempfile
from pathlib import Path

import bcrypt
from fastapi.testclient import TestClient


def main():
    with tempfile.TemporaryDirectory() as tmp:
        origin = "https://desk.example"
        password = secrets.token_urlsafe(24)
        os.environ.update(APP_ENV="production", PUBLIC_ORIGIN=origin, DEBUG="false",
                          DATABASE_URL="sqlite:///" + (Path(tmp)/"test.db").as_posix(),
                          OWNER_PASSWORD_HASH=bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode())
        from backend.app.main import app
        from backend.app.core.database import SessionLocal, engine
        from backend.app.models.user import User
        with TestClient(app, base_url=origin, follow_redirects=False) as client:
            with SessionLocal() as db:
                assert db.query(User).count() == 0
            assert client.get("/api/health").status_code == 200
            assert client.get("/desk.html").status_code == 303
            assert client.get("/api/v1/records").status_code == 401
            headers = {"Origin": origin}
            assert client.post("/signin", data={"password": password}).status_code == 403
            assert client.post("/signin", headers=headers, data={"password": "wrong"}).status_code == 401
            response = client.post("/signin", headers=headers, data={"password": password})
            assert response.status_code == 303
            cookie = response.headers["set-cookie"].lower()
            assert all(flag in cookie for flag in ("secure", "httponly", "samesite=strict"))
            assert "Sign out" in client.get("/desk.html").text
            assert client.get("/api/v1/records").json() == []
            assert client.post("/api/v1/opportunities/discover", json={}, headers=headers).status_code == 200
            assert client.post("/api/v1/auth/register", headers=headers, json={}).status_code in (404,405)
            saved = dict(client.cookies)
            assert client.post("/signout", headers=headers).status_code == 303
            client.cookies.update(saved)
            assert client.get("/api/v1/records").status_code == 401
        engine.dispose()
        print("Production owner access checks passed")


if __name__ == "__main__":
    main()
