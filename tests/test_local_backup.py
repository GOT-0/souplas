import hashlib
import importlib.util
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from souplas.domains.media.errors import MediaUnavailable

SPEC = importlib.util.spec_from_file_location(
    "verify_local_backup", Path(__file__).resolve().parents[1] / "scripts/verify_local_backup.py"
)
assert SPEC is not None and SPEC.loader is not None
backup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(backup)


def test_schema_normalization_preserves_values_and_operators():
    source = (
        "CHECK (status = ANY ((ARRAY['draft'::character varying, "
        "'it''s done'::character varying])::text[]))"
    )
    restored = (
        "CHECK (status = ANY (ARRAY[('draft'::character varying)::text, "
        "('it''s done'::character varying)::text]))"
    )
    canonical = backup.canonical_definition(source)
    assert canonical == restored
    assert canonical == backup.canonical_definition(restored)
    assert canonical != backup.canonical_definition(source.replace("draft", "published"))
    assert canonical != backup.canonical_definition(source.replace(" = ", " <> "))
    assert (
        backup.canonical_definition("SELECT ARRAY[column]::text[]")
        == "SELECT ARRAY[column]::text[]"
    )


def test_media_backup_round_trip_and_corruption(tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "ROOT", tmp_path)
    storage = tmp_path / "media"
    storage.mkdir()
    key = uuid.uuid4().hex + ".png"
    data = b"\x00\xff\x80\r\nmedia backup bytes"
    source = storage / key
    source.write_bytes(data)
    expected = [
        {"storage_key": key, "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)}
    ]
    archive = tmp_path / "media.zip"
    manifest = backup.archive_media(storage, archive, expected)
    target = tmp_path / ".tmp" / "restored-media"
    target.parent.mkdir()
    backup.restore_media(archive, target, manifest)
    assert not target.exists()
    assert source.read_bytes() == data
    with zipfile.ZipFile(archive, "w") as content:
        content.writestr(key, b"damaged")
    with pytest.raises(RuntimeError, match="diff"):
        backup.restore_media(archive, target, manifest)
    assert not target.exists()
    source.write_bytes(b"corrupt source")
    with pytest.raises(MediaUnavailable):
        backup.archive_media(storage, tmp_path / "invalid.zip", expected)
    assert not (tmp_path / "invalid.zip").exists()


@pytest.mark.parametrize("name", ["../outside.txt", "nested/../../outside.txt", "..\\outside.txt"])
def test_media_restore_rejects_paths_outside_temporary_directory(tmp_path, monkeypatch, name):
    monkeypatch.setattr(backup, "ROOT", tmp_path)
    target = tmp_path / ".tmp" / "restored-media"
    target.parent.mkdir()
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as content:
        content.writestr(name, b"must never be extracted")
    with pytest.raises(RuntimeError, match="Chemin"):
        backup.restore_media(archive, target, {})
    assert not (tmp_path / "outside.txt").exists()
    assert not target.exists()


async def test_backup_refuses_nonlocal_environment_before_any_side_effect(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("No files, database or Docker calls are allowed for this environment")

    monkeypatch.setattr(backup, "prepare_directory", unexpected)
    monkeypatch.setattr(backup, "create_async_engine", unexpected)
    monkeypatch.setattr(backup, "docker_command", unexpected)
    for environment, url in (
        ("production", "postgresql+asyncpg://souplas@127.0.0.1/souplas"),
        ("development", "postgresql+asyncpg://souplas@example.org/souplas"),
        ("development", "postgresql+asyncpg://souplas@localhost/another_database"),
    ):
        monkeypatch.setattr(
            backup,
            "get_settings",
            lambda environment=environment, url=url: SimpleNamespace(
                app_env=environment, database_url=SecretStr(url)
            ),
        )
        with pytest.raises(RuntimeError):
            await backup.verify()
