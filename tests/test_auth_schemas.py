import pytest
from pydantic import ValidationError

from souplas.schemas.auth import RegisterInput, ResetPasswordInput


def test_reader_registration_confirms_password_without_echoing_it() -> None:
    password = "Sensitive reader password 1234"
    with pytest.raises(ValidationError) as error:
        RegisterInput.model_validate(
            {
                "email": "reader@example.org",
                "display_name": "Reader Name",
                "password": password,
                "confirm_password": "Other sensitive password 1234",
            }
        )
    assert "Les mots de passe ne correspondent pas" in str(error.value)
    assert password not in str(error.value)
    assert "Other sensitive password 1234" not in str(error.value)


def test_article_return_must_be_local_public_article() -> None:
    with pytest.raises(ValidationError):
        RegisterInput.model_validate(
            {
                "email": "reader@example.org",
                "display_name": "Reader Name",
                "password": "Sensitive reader password 1234",
                "return_to": "//outside.example.org",
            }
        )


def test_reset_requires_matching_passwords_when_confirmation_is_supplied() -> None:
    with pytest.raises(ValidationError):
        ResetPasswordInput.model_validate(
            {
                "token": "local-reset-token-1234567890",
                "password": "Sensitive reader password 1234",
                "confirm_password": "Another reader password 1234",
            }
        )
