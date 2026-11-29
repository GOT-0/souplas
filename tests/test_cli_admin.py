import builtins
from types import SimpleNamespace

import pytest

from souplas import cli


def _identity(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter(["admin@example.org", "Administrateur test"])
    monkeypatch.setattr(builtins, "input", lambda _: next(answers))


def test_admin_registration_single_prompt_keeps_password_masked(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _identity(monkeypatch)
    calls: list[str] = []

    def masked_input(prompt: str) -> str:
        calls.append(prompt)
        return "Example password 1234"

    monkeypatch.setattr(cli.getpass, "getpass", masked_input)
    data = cli.admin_registration(single_prompt=True)
    assert data.password.get_secret_value() == "Example password 1234"
    assert len(calls) == 1
    assert "Example password 1234" not in capsys.readouterr().out
    assert "Example password 1234" not in repr(data)


def test_admin_registration_default_rejects_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    _identity(monkeypatch)
    passwords = iter(["Example password 1234", "Different password 1234"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: next(passwords))
    with pytest.raises(SystemExit, match="Les mots de passe ne correspondent pas"):
        cli.admin_registration()


def test_admin_registration_single_prompt_preserves_password_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _identity(monkeypatch)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "short")
    with pytest.raises(SystemExit, match="longueur du mot de passe invalide"):
        cli.admin_registration(single_prompt=True)


def test_super_admin_promotion_prompts_for_existing_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    password = "Example password 1234"
    received: list[tuple[str, str]] = []

    async def promote(email: str, value: str) -> None:
        received.append((email, value))

    monkeypatch.setattr(cli.sys, "argv", ["souplas.cli", "promote-super-admin"])
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(builtins, "input", lambda _: " admin@example.org ")
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: password)
    monkeypatch.setattr(cli, "promote_super_admin", promote)
    cli.main()
    assert received == [("admin@example.org", password)]
    assert password not in capsys.readouterr().out
