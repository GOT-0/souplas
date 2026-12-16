"""Opt-in publication selection through Next.js, the real API and PostgreSQL."""

import asyncio
import os
import shutil
import socket
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import uvicorn
from sqlalchemy.ext.asyncio import AsyncSession

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import DatabaseSession, get_auth_service
from souplas.db.session import get_db_session
from souplas.domains.auth.service import AuthService
from souplas.domains.editorial.service import EditorialService
from souplas.main import create_app
from souplas.schemas.editorial import PublicationCreate
from test_release_selection import prepared_group

WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.skipif(
    os.environ.get("SOUPLAS_TEST_RELEASE_BROWSER") != "1", reason="Opt-in real browser test"
)
async def test_release_browser_round_trip(auth_db: AuthDatabase, reporting_actors: ReportingActors):
    node = shutil.which("node")
    assert node and await asyncio.to_thread((WEB / ".next" / "BUILD_ID").exists)
    article = await prepared_group(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        direct = await EditorialService(auth).create(
            reporting_actors.super_admin.principal,
            PublicationCreate(
                language="fr",
                title="Article fictif du Super Admin",
                excerpt="Résumé fictif",
                body="Contenu de contrôle de la publication directe.",
                public_references="Travail original fictif.",
                geographic_scope="national",
                category="editorial",
            ),
        )
    app = create_app()
    lock = asyncio.Lock()

    async def database_override() -> AsyncIterator[AsyncSession]:
        async with lock, auth_db.factory() as session:
            yield session

    def auth_override(session: DatabaseSession) -> AuthService:
        return AuthService(session, auth_db.settings)

    app.dependency_overrides[get_db_session] = database_override
    app.dependency_overrides[get_auth_service] = auth_override
    bound = socket.socket()
    bound.bind(("127.0.0.1", 0))
    port = bound.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(app, lifespan="off", log_level="warning", access_log=False)
    )
    task = asyncio.create_task(server.serve(sockets=[bound]))
    try:
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.1)
        assert server.started
        env = {
            **os.environ,
            "SOUPLAS_RELEASE_TEST_API": f"http://127.0.0.1:{port}",
            "SOUPLAS_RELEASE_TEST_SUPER": reporting_actors.super_admin.token,
            "SOUPLAS_RELEASE_TEST_ADMIN": reporting_actors.admin.token,
            "SOUPLAS_RELEASE_TEST_ID": str(article.id),
            "SOUPLAS_RELEASE_TEST_DIRECT": str(direct.id),
        }
        process = await asyncio.create_subprocess_exec(
            node,
            "tests/release.mjs",
            cwd=WEB,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), timeout=300)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise
        assert process.returncode == 0, output.decode("utf-8", errors="replace")
    finally:
        server.should_exit = True
        await asyncio.wait_for(task, timeout=15)
        bound.close()
