"""Destructive operations are restricted to fresh, isolated test databases."""
import json
import os
import secrets
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4
import bcrypt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.engine import make_url


def run(tmp):
    origin = "https://desk.example"
    password = secrets.token_urlsafe(24)
    second = secrets.token_urlsafe(24)
    hashed = lambda s: bcrypt.hashpw(s.encode(), bcrypt.gensalt()).decode()
    url = make_url(os.environ["TEST_PG"])
    assert url.host in ("127.0.0.1", "localhost")
    os.environ.update(APP_ENV="production", DEBUG="false", PUBLIC_ORIGIN=origin,
                      OWNER_PASSWORD_HASH=hashed(password),
                      WORKSPACE_ACCOUNTS=json.dumps({"researcher": hashed(second)}),
                      DATABASE_URL=os.environ["TEST_PG"], REDIS_URL=os.environ["TEST_REDIS"],
                      QUEUE_NAME="check_"+uuid4().hex)
    from backend.app.main import app
    from backend.app.api.workspaces import queue
    from backend.app.core.database import Base, engine, session_for
    from backend.app.models.record import CollectedRecord
    from operations.migrate import migrate
    from rq import SimpleWorker
    from rq.serializers import JSONSerializer

    source = tmp/"legacy.db"
    legacy = create_engine("sqlite:///" + str(source))
    Base.metadata.create_all(legacy)
    with legacy.begin() as c:
        c.execute(CollectedRecord.__table__.insert(), [{
            "id": i, "title": title, "original_url": f"https://s{i}.example/a",
            "content_fingerprint": f"record{i}", "description": "Accounts"
        } for i, title in enumerate(["Manual invoice matching takes hours",
                                     "Invoice matching is manual and slow"], 7)])
    legacy.dispose()
    assert migrate(source)["collected_records"] == 2
    try:
        migrate(source)
    except ValueError as e:
        assert "empty target" in str(e)
    else:
        raise AssertionError("Repeat migration should refuse nonempty targets")
    print("Migration and repeat-import protection passed", flush=True)
    with TestClient(app, base_url=origin, follow_redirects=False, headers={"origin": origin}) as c:
        def login(account, secret):
            c.cookies.clear()
            response = c.post("/signin", data={"account": account, "password": secret})
            assert response.status_code == 303, response.status_code
        def search():
            res = c.post("/api/v1/search", json={"query":"invoice matching","provider":"local"})
            assert res.status_code == 200, res.text
            return res.json()["results"]
        login("owner", password)
        assert len(search()) == 2
        with session_for("owner") as db:
            extra = CollectedRecord(title="Owner extra", original_url="https://extra.example", content_fingerprint="extra")
            db.add(extra)
            db.commit()
            assert extra.id == 9
        assert c.get("/api/operations").status_code == 200
        endpoint = "/api/v1/workspace"
        assert c.put(endpoint+"/briefs",json={"revision":0,"items":[{"title":"private"}]}).status_code == 200
        assert c.post("/api/v1/research/projects",json={"title":"Owner research"}).status_code == 200
        job = c.post(endpoint+"/jobs",json={"similarity_threshold":.22})
        assert job.status_code == 202, job.text
        path = endpoint+"/jobs/"+job.json()["id"]
        login("researcher", second)
        assert c.get("/api/operations").status_code == 403
        assert c.get(path).status_code == 404
        assert c.get(endpoint+"/briefs").json()["items"] == []
        assert c.get("/api/v1/records").json() == []
        assert c.get("/api/v1/research/projects").json() == []
        assert not search()
        assert c.post("/api/v1/research/projects",json={"title":"Separate research"}).status_code == 200
        q = queue()
        SimpleWorker([q],connection=q.connection,serializer=JSONSerializer).work(burst=True)
        assert c.get(path).status_code == 404
        login("owner", password)
        response = c.get(path).json()
        assert response["state"] == "finished" and response["result"]["records_scanned"] == 3, response
        assert [r["title"] for r in c.get("/api/v1/research/projects").json()] == ["Owner research"]
        print("Workspace isolation, Redis worker, monitoring, search passed", flush=True)

    restore = "scout_restore_"+uuid4().hex[:10]
    env = dict(os.environ, PGHOST=url.host, PGPORT=str(url.port or 5432),
               PGUSER=url.username, PGDATABASE=url.database, PGPASSWORD=url.password or "",
               RESTORE_DATABASE=restore, BACKUP_DIR=str(tmp))
    archive = subprocess.check_output(["sh","operations/backup.sh"],env=env,text=True).strip()
    subprocess.run(["sh","operations/restore.sh",archive],env=env,check=True)
    recovered = create_engine(url.set(database=restore))
    checked = 0
    for schema in ["public","ws_researcher"]:
        with engine.connect() as a, recovered.connect() as b:
            assert set(inspect(b).get_table_names(schema=schema)) == set(Base.metadata.tables)
            for table in Base.metadata.sorted_tables:
                query = select(table).order_by(table.c.id)
                opts = {"schema_translate_map": {None: schema}}
                assert a.execute(query,execution_options=opts).all() == b.execute(query,execution_options=opts).all(), table.name
                checked += 1
    print("Restore verified:",checked,"tables in two schemas,",Path(archive).stat().st_size,"bytes")
    recovered.dispose()
    engine.dispose()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
