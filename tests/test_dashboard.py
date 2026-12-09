"""The evaluation page (protocol v2): access by role, the former address."""

import httpx2
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from bench.llm.http import make_http_client
from bench.models import User, UserRole
from bench.settings import Settings
from tests.conftest import login
from tests.test_judges import settings as settings
from tests.test_runs import engine as engine


def client_for(engine: sa.Engine, settings: Settings) -> TestClient:
    from bench.web.app import create_app

    http_client = make_http_client(httpx2.MockTransport(lambda _r: httpx2.Response(500)))
    s = settings.model_copy(update={"database_url": str(engine.url)})
    return TestClient(create_app(s, http_client=http_client))


def as_role(client: TestClient, engine: sa.Engine, email: str, role: UserRole) -> None:
    login(client, email)
    with Session(engine) as db:
        user = db.exec(select(User).where(User.email == email)).one()
        user.role = role
        db.commit()


def test_empty_dashboard_and_roles(engine: sa.Engine, settings: Settings) -> None:
    with client_for(engine, settings) as client:
        login(client, "pending@example.org")
        assert client.get("/dashboard").status_code == 403
        client.cookies.clear()
        as_role(client, engine, "viewer@example.org", UserRole.VIEWER)
        page = client.get("/dashboard").text
        assert "<h1>Auswertung</h1>" in page and "Richtiges Ergebnis, richtige Gründe?" in page
        assert "Noch keine ausgewerteten Läufe für diese Verfahrensart" in page
        assert 'href="/dashboard"' in page and 'href="/cases"' not in page
        assert "epistemi" not in page.lower()
        r = client.get("/dashboard/v2?art=vfgh_art144&alle=1", follow_redirects=False)
        assert r.status_code == 301
        assert r.headers["location"] == "/dashboard?art=vfgh_art144&alle=1"
