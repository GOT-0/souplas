class NewsletterError(Exception):
    status_code = 409
    message = "Operation incompatible avec cet abonnement ou cette campagne."


class NewsletterNotFound(NewsletterError):
    status_code = 404
    message = "Campagne ou abonnement introuvable."


class NewsletterVersionConflict(NewsletterError):
    message = "La version a change. Relire la campagne avant de retenter."


class NewsletterInvalidToken(NewsletterError):
    status_code = 400
    message = "Lien invalide, deja utilise ou expire."
