class ReportingError(Exception):
    status_code = 409
    message = "Operation incompatible avec le statut ou la version actuelle."


class ReportingNotFound(ReportingError):
    status_code = 404
    message = "Sujet ou rapport introuvable."


class ReportingInvalid(ReportingError):
    status_code = 422
    message = "Affectation ou decision invalide."
