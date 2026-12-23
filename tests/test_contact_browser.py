"""Opt-in Next.js/browser round trip against the real API and isolated PostgreSQL."""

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
from souplas.main import create_app
from test_editorial_workflow import released

WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.skipif(
    os.environ.get("SOUPLAS_TEST_CONTACT_BROWSER") != "1", reason="Opt-in real browser test"
)
async def test_contact_browser_round_trip(auth_db: AuthDatabase, reporting_actors: ReportingActors):
    web = WEB
    node = shutil.which("node")
    assert node and await asyncio.to_thread((web / ".next" / "BUILD_ID").exists), (
        "Build web before this test"
    )
    await released(auth_db, reporting_actors)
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
            "SOUPLAS_CONTACT_TEST_API": f"http://127.0.0.1:{port}",
            "SOUPLAS_CONTACT_TEST_ADMIN": reporting_actors.admin.token,
            "SOUPLAS_CONTACT_TEST_EDITOR": reporting_actors.editor.token,
        }
        process = await asyncio.create_subprocess_exec(
            node,
            "tests/contact.mjs",
            cwd=web,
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
