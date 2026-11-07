class AnalyticsError(Exception):
    status_code = 400
    message = "Recu invalide, expire ou incompatible avec cet evenement."


class AnalyticsNotFound(AnalyticsError):
    status_code = 404
    message = "Contenu public introuvable."


class AnalyticsVersionConflict(AnalyticsError):
    status_code = 409
    message = "Le contenu a change ou n'est plus visible."
