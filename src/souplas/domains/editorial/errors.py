class EditorialError(Exception):
    status_code = 409
    message = "Operation incompatible avec le statut actuel."


class EditorialNotFound(EditorialError):
    status_code = 404
    message = "Publication, traduction ou revision introuvable."


class EditorialInvalidFilters(EditorialError):
    status_code = 422
    message = "Filtres geographiques ou dates incompatibles."


class EditorialInvalidContent(EditorialError):
    status_code = 422
    message = "Contenu enrichi ou références non valides."


class EditorialVersionConflict(EditorialError):
    message = "La version a change. Relire la publication avant de retenter."


class EditorialSlugConflict(EditorialError):
    message = "Ce slug est deja utilise pour cette langue."


class EditorialInvalidReport(EditorialError):
    message = "La publication exige un rapport accepte avec sa revision conservee."


class EditorialIncompleteDraft(EditorialError):
    message = (
        "Complétez le résumé, le contenu, le classement et les références publiques "
        "avant de soumettre l'article."
    )
