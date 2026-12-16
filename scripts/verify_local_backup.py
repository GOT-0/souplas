"""Back up local application data and verify a restore in a disposable database.

Run from the repository with ``uv run python scripts/verify_local_backup.py``.
Artifacts stay under the ignored .tmp directory. No secrets are copied or printed.
"""

import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import uuid
import zipfile
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from souplas.core.config import get_settings
from souplas.domains.auth.security import decrypt
from souplas.domains.media.storage import LocalMediaStorage

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "compose.yaml"
VARCHAR_LITERAL = r"'(?:[^']|'')*'::character varying"
TEXT_ARRAY = re.compile(
    rf"\(ARRAY\[(?P<values>{VARCHAR_LITERAL}(?:,\s*{VARCHAR_LITERAL})*)\]\)::text\[\]"
)


def canonical_definition(definition: str) -> str:
    # PostgreSQL reparses a literal varchar[] -> text[] cast during restore
    # as individual varchar -> text casts. Normalize only this exact rewrite;
    # values, operators and every other part of the definition stay intact.
    return TEXT_ARRAY.sub(
        lambda match: (
            "ARRAY["
            + ", ".join(
                f"({value})::text" for value in re.findall(VARCHAR_LITERAL, match["values"])
            )
            + "]"
        ),
        definition,
    )


def docker_command(
    *arguments: str, source: Path | None = None, destination: Path | None = None
) -> str:
    docker = shutil.which("docker")
    if docker is None:
        raise RuntimeError("Docker est nécessaire à cet essai local.")
    with ExitStack() as streams:
        input_stream = streams.enter_context(source.open("rb")) if source else subprocess.DEVNULL
        output_stream = (
            streams.enter_context(destination.open("xb")) if destination else subprocess.PIPE
        )
        result = subprocess.run(
            [docker, "compose", "-f", str(COMPOSE), "exec", "-T", "db", *arguments],
            cwd=ROOT,
            stdin=input_stream,
            stdout=output_stream,
            stderr=subprocess.PIPE,
            check=False,
        )
    if result.returncode:
        first_line = result.stderr.decode("utf-8", errors="replace").splitlines()
        raise RuntimeError(first_line[0] if first_line else "Commande Docker échouée.")
    return result.stdout.decode("utf-8").strip() if not destination else ""


async def database_manifest(connection: AsyncConnection) -> dict[str, Any]:
    await connection.execute(text("SET LOCAL search_path TO public"))
    await connection.execute(text("SET LOCAL TIME ZONE 'UTC'"))
    tables = list(
        await connection.scalars(
            text("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
        )
    )
    result: dict[str, Any] = {"tables": {}}
    for table in tables:
        quoted = '"' + table.replace('"', '""') + '"'
        digest, count = hashlib.sha256(), 0
        async with connection.stream(
            text(f"SELECT to_jsonb(t)::text AS payload FROM public.{quoted} t ORDER BY payload")
        ) as rows:
            async for value in rows.scalars():
                digest.update(value.encode("utf-8") + b"\n")
                count += 1
        result["tables"][table] = {"rows": count, "sha256": digest.hexdigest()}
    definitions = await connection.execute(
        text("""
        SELECT 'constraint' AS kind, c.conrelid::regclass::text || ':' || c.conname || ':' ||
            pg_get_constraintdef(c.oid) AS definition
        FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public'
        UNION ALL SELECT 'index', tablename || ':' || indexdef
            FROM pg_indexes WHERE schemaname='public'
        UNION ALL SELECT 'function', pg_get_functiondef(p.oid) FROM pg_proc p
            JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind='f'
        UNION ALL SELECT 'trigger', pg_get_triggerdef(t.oid) FROM pg_trigger t
            JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND NOT t.tgisinternal
        UNION ALL SELECT 'column', c.relname || ':' || a.attnum || ':' || a.attname || ':' ||
            format_type(a.atttypid,a.atttypmod) || ':' || a.attnotnull || ':' ||
            a.attidentity::text || ':' || a.attgenerated::text || ':' ||
            COALESCE(pg_get_expr(d.adbin,d.adrelid),'')
            FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid
            JOIN pg_namespace n ON n.oid=c.relnamespace
            LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
            WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
                AND a.attnum>0 AND NOT a.attisdropped
        UNION ALL SELECT 'enum', t.typname || ':' || e.enumsortorder || ':' || e.enumlabel
            FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid
            JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public'
        UNION ALL SELECT 'sequence', to_jsonb(s)::text FROM pg_sequences s
            WHERE schemaname='public'
        ORDER BY kind, definition
    """)
    )
    schema = [
        [kind, canonical_definition(definition) if kind in ("constraint", "index") else definition]
        for kind, definition in definitions
    ]
    result["schema_sha256"] = hashlib.sha256(
        json.dumps(schema, ensure_ascii=True).encode()
    ).hexdigest()
    result["schema_parts"] = {
        kind: hashlib.sha256(
            json.dumps(
                [definition for category, definition in schema if category == kind],
                ensure_ascii=True,
            ).encode()
        ).hexdigest()
        for kind in sorted({kind for kind, _ in schema})
    }
    result["alembic_head"] = await connection.scalar(
        text("SELECT version_num FROM alembic_version")
    )
    extensions = await connection.execute(
        text("""
        SELECT e.extname AS name, n.nspname AS schema, e.extversion AS version
        FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace ORDER BY e.extname
        """)
    )
    result["extensions"] = [dict(row) for row in extensions.mappings()]
    return result


def archive_media(root: Path, destination: Path, expected: list[dict[str, Any]]) -> dict[str, Any]:
    manifest = {}
    storage = LocalMediaStorage(root)
    for asset in expected:
        # The storage implementation checks the path, checksum and byte count.
        storage.read(asset["storage_key"], asset["sha256"], asset["size_bytes"])
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")) if root.exists() else []:
            if path.is_symlink() or path.is_junction():
                raise RuntimeError(
                    "Un lien dans le stockage média demande une vérification manuelle."
                )
            if path.is_file():
                relative = path.relative_to(root).as_posix()
                data = path.read_bytes()
                manifest[relative] = {
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
                archive.writestr(relative, data)
    with zipfile.ZipFile(destination) as archive:
        for asset in expected:
            data = archive.read(asset["storage_key"])
            if (
                len(data) != asset["size_bytes"]
                or hashlib.sha256(data).hexdigest() != asset["sha256"]
            ):
                raise RuntimeError("La copie d'un média référencé ne correspond pas à la base.")
    return manifest


def restore_media(archive_path: Path, target: Path, expected: dict[str, Any]) -> None:
    if not target.resolve().is_relative_to(ROOT):
        raise RuntimeError("La restauration média doit rester dans le projet.")
    target.mkdir(mode=0o700)
    try:
        with zipfile.ZipFile(archive_path) as archive:
            for name in archive.namelist():
                member = PurePosixPath(name)
                if member.is_absolute() or ".." in member.parts or "\\" in name:
                    raise RuntimeError("Chemin d'archive non autorisé.")
                output = target.joinpath(*member.parts)
                if not output.resolve().is_relative_to(target.resolve()):
                    raise RuntimeError("Chemin de restauration hors du répertoire temporaire.")
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(archive.read(name))
        actual = {
            path.relative_to(target).as_posix(): {
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            for path in target.rglob("*")
            if path.is_file()
        }
        if actual != expected:
            raise RuntimeError("La restauration des médias diffère de la sauvegarde.")
    finally:
        resolved = target.resolve()
        if resolved.is_relative_to(ROOT / ".tmp") and resolved.name == "restored-media":
            shutil.rmtree(resolved)


def prepare_directory() -> Path:
    directory = (
        ROOT
        / ".tmp"
        / "backups"
        / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:12])
    )
    if not directory.resolve().is_relative_to(ROOT):
        raise RuntimeError("La destination doit rester dans le projet.")
    directory.mkdir(parents=True, mode=0o700)
    return directory


async def verify() -> Path:
    settings = get_settings()
    url = make_url(settings.database_url.get_secret_value())
    if settings.app_env != "development" or url.host not in ("localhost", "127.0.0.1"):
        raise RuntimeError("Cet outil est réservé à la base locale de développement.")
    if url.database != "souplas" or url.username != "souplas":
        raise RuntimeError("La cible doit correspondre au service db local du projet.")
    directory = await asyncio.to_thread(prepare_directory)
    dump = directory / "database.dump"
    archive = directory / "media.zip"
    target = "souplas_restore_" + uuid.uuid4().hex[:16]
    container_list = f"/tmp/{target}.list"
    created = False
    list_copied = False
    engine = create_async_engine(url, hide_parameters=True)
    restored_engine = create_async_engine(url.set(database=target), hide_parameters=True)
    try:
        async with engine.connect() as base:
            connection = await base.execution_options(isolation_level="REPEATABLE READ")
            async with connection.begin():
                await connection.execute(text("SET TRANSACTION READ ONLY"))
                cluster = str(
                    await connection.scalar(
                        text("SELECT system_identifier FROM pg_control_system()")
                    )
                )
                docker_cluster = await asyncio.to_thread(
                    docker_command,
                    "psql",
                    "-U",
                    "souplas",
                    "-d",
                    "souplas",
                    "-Atc",
                    "SELECT system_identifier FROM pg_control_system();",
                )
                if cluster != docker_cluster:
                    raise RuntimeError("Le service Docker ne correspond pas à la base configurée.")
                snapshot = await connection.scalar(text("SELECT pg_export_snapshot()"))
                expected = await database_manifest(connection)
                assets = list(
                    (
                        await connection.execute(
                            text("SELECT storage_key,sha256,size_bytes FROM media_assets")
                        )
                    ).mappings()
                )
                await asyncio.to_thread(
                    docker_command,
                    "pg_dump",
                    "-U",
                    "souplas",
                    "-d",
                    "souplas",
                    "-Fc",
                    "--schema=public",
                    "--no-owner",
                    "--no-acl",
                    f"--snapshot={snapshot}",
                    destination=dump,
                )
                media = await asyncio.to_thread(
                    archive_media, settings.media_storage_path, archive, assets
                )
        await asyncio.to_thread(
            docker_command, "createdb", "-U", "souplas", "-T", "template0", target
        )
        created = True
        # A schema-filtered dump omits extension declarations and their members.
        # Recreate the exact dependencies before restoring the application schema.
        for extension in expected["extensions"]:
            name = '"' + extension["name"].replace('"', '""') + '"'
            schema = '"' + extension["schema"].replace('"', '""') + '"'
            version = "'" + extension["version"].replace("'", "''") + "'"
            await asyncio.to_thread(
                docker_command,
                "psql",
                "-U",
                "souplas",
                "-d",
                target,
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f"CREATE EXTENSION IF NOT EXISTS {name} WITH SCHEMA {schema} VERSION {version};",
            )
        # template0 already provides public. Exclude only its CREATE SCHEMA
        # entry, preserving every table, function, trigger and data entry.
        listing = await asyncio.to_thread(docker_command, "pg_restore", "--list", source=dump)
        restore_list = directory / "restore.list"
        restore_list.write_text(
            "\n".join(line for line in listing.splitlines() if " SCHEMA - public " not in line)
            + "\n",
            encoding="utf-8",
        )
        await asyncio.to_thread(docker_command, "tee", container_list, source=restore_list)
        list_copied = True
        await asyncio.to_thread(
            docker_command,
            "pg_restore",
            "-U",
            "souplas",
            "-d",
            target,
            "--use-list",
            container_list,
            "--no-owner",
            "--no-acl",
            "--exit-on-error",
            "--single-transaction",
            source=dump,
        )
        async with restored_engine.begin() as connection:
            actual = await database_manifest(connection)
            if actual != expected:
                differences = [key for key in expected if expected[key] != actual.get(key)]
                schema_parts = [
                    key
                    for key in expected["schema_parts"]
                    if expected["schema_parts"][key] != actual["schema_parts"].get(key)
                ]
                raise RuntimeError(
                    f"La restauration diffère : {differences}; catégories : {schema_parts}."
                )
            contacts = await connection.scalars(
                text("SELECT payload_ciphertext FROM contact_messages")
            )
            verified_contacts = 0
            for payload in contacts:
                json.loads(decrypt(settings, payload))
                verified_contacts += 1
        await asyncio.to_thread(restore_media, archive, directory / "restored-media", media)
        report = {
            "verified_at": datetime.now(UTC).isoformat(),
            "status": "verified",
            "database": expected,
            "media": media,
            "contacts_decrypted": verified_contacts,
            "secret_keys_copied": False,
        }

        def save_report() -> None:
            report["artifacts"] = {
                path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (dump, archive)
            }
            (directory / "manifest.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        await asyncio.to_thread(save_report)
        return directory
    finally:
        await restored_engine.dispose()
        await engine.dispose()
        try:
            if list_copied:
                await asyncio.to_thread(docker_command, "rm", "--", container_list)
        finally:
            if created:
                # Only this run's newly created, unserved database may be removed.
                if not target.startswith("souplas_restore_") or len(target) != 32:
                    raise RuntimeError("Nom de base temporaire inattendu.")
                await asyncio.to_thread(
                    docker_command, "dropdb", "-U", "souplas", "--force", target
                )


if __name__ == "__main__":
    print("Sauvegarde et restauration locale vérifiées :", asyncio.run(verify()))
