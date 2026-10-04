from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.db.session import get_db_session
from souplas.main import app


async def test_liveness() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("database_available", [True, False])
async def test_readiness(database_available: bool) -> None:
    session = AsyncMock(spec=AsyncSession)
    if not database_available:
        session.execute.side_effect = ConnectionError("Database unavailable")

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/health/ready")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == (200 if database_available else 503)
    assert response.json() == {"status": "ok" if database_available else "unavailable"}
    session.execute.assert_awaited_once()
