"""Inspect database targets without printing credentials or connection strings."""

import asyncio
import json
import os
import subprocess

import asyncpg
from dotenv import dotenv_values
from sqlalchemy.engine import URL, make_url

from souplas.core.config import Settings


def main() -> None:
    values = dotenv_values(".env")
    settings = Settings()
    database_url = settings.database_url.get_secret_value()
    url = make_url(database_url)
    print(
        f"Effective target: user={url.username}, host={url.host}, port={url.port}, "
        f"database={url.database}"
    )
    print(f"Terminal DATABASE_URL defined: {'DATABASE_URL' in os.environ}")
    print(f"Terminal POSTGRES_PASSWORD defined: {'POSTGRES_PASSWORD' in os.environ}")
    print(f"Effective URL matches .env: {database_url == values.get('DATABASE_URL')}")
    result = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        capture_output=True,
        text=True,
        check=True,
    )
    compose = json.loads(result.stdout)
    container_id = subprocess.run(
        ["docker", "compose", "ps", "-q", "db"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    container = subprocess.run(
        ["docker", "inspect", container_id],
        capture_output=True,
        text=True,
        check=True,
    )
    environment = dict(
        item.split("=", 1) for item in json.loads(container.stdout)[0]["Config"]["Env"]
    )
    print(
        "URL password matches Compose: "
        f"{url.password == compose['services']['db']['environment']['POSTGRES_PASSWORD']}"
    )
    print(
        "URL password matches container initialization environment: "
        f"{url.password == environment.get('POSTGRES_PASSWORD')}"
    )
    docker_url = make_url(compose["services"]["api"]["environment"]["DATABASE_URL"])
    docker_matches = all(
        (
            docker_url.username == environment.get("POSTGRES_USER"),
            docker_url.password == url.password,
            docker_url.database == environment.get("POSTGRES_DB"),
            docker_url.host == "db",
            docker_url.port == 5432,
        )
    )
    print(f"Docker URL matches container credentials and internal endpoint: {docker_matches}")
    tcp_check = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "db",
            "sh",
            "-c",
            'PGPASSWORD="$POSTGRES_PASSWORD" exec psql -h 127.0.0.1 '
            '-U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1',
        ],
        input="SELECT version(), current_database(), current_user;\n",
        capture_output=True,
        text=True,
    )
    print(f"Container TCP authentication succeeds: {tcp_check.returncode == 0}")
    if tcp_check.returncode == 0:
        print(tcp_check.stdout)
    asyncio.run(probe_targets(url))


async def probe_targets(url: URL) -> None:
    targets = dict.fromkeys(
        [
            (url.host or "127.0.0.1", url.port or 5432),
            ("localhost", 5432),
            ("127.0.0.1", 5432),
            ("::1", 5432),
        ]
    )
    for host, port in targets:
        connection = None
        try:
            connection = await asyncpg.connect(
                host=host,
                port=port,
                user=url.username,
                password=url.password,
                database=url.database,
                timeout=5,
            )
            row = await connection.fetchrow(
                "SELECT version(), current_database(), current_user, "
                "inet_server_addr()::text, inet_server_port(), "
                "(SELECT system_identifier::text FROM pg_control_system()) AS cluster_id"
            )
            print(f"{host}:{port}: {dict(row) if row else 'no result'}")
        except Exception as exc:
            print(f"{host}:{port}: {type(exc).__name__}")
        finally:
            if connection is not None:
                await connection.close()


if __name__ == "__main__":
    main()
