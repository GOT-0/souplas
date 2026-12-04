class AuthError(Exception):
    status_code = 401
    message = "Identifiants ou session invalides."


class InvalidActionToken(AuthError):
    status_code = 400
    message = "Jeton invalide ou expire."


class InvalidCurrentPassword(AuthError):
    status_code = 400
    message = "Mot de passe actuel incorrect."


class AccountConflict(AuthError):
    status_code = 409
    message = "Cette adresse electronique est deja utilisee ou inchangée."


class AvatarNotFound(AuthError):
    status_code = 404
    message = "Photo de profil introuvable."


class MFARequired(AuthError):
    message = "Un code MFA est requis."


class MFASetupRequired(AuthError):
    status_code = 403
    message = "Configurer et verifier la MFA avant cette operation."


class MFAAlreadyConfigured(AuthError):
    status_code = 409
    message = "La MFA est deja configuree."


class BootstrapRefused(AuthError):
    status_code = 409
    message = "Un administrateur ou un compte avec cette adresse existe deja."


class SuperAdminBootstrapRefused(AuthError):
    status_code = 409
    message = "Un super administrateur existe deja."


class AccountAlreadyActive(AuthError):
    status_code = 409
    message = "Ce compte ne peut plus etre active."


class AuthConfigurationError(AuthError):
    status_code = 503
    message = "La configuration d'authentification est incomplete."


class RateLimited(AuthError):
    status_code = 429
    message = "Trop de tentatives. Reessayer plus tard."

    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
