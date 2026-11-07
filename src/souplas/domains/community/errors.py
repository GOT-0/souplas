class CommunityError(Exception):
    status_code = 409
    message = "Operation incompatible avec ce commentaire ou signalement."


class CommunityNotFound(CommunityError):
    status_code = 404
    message = "Commentaire, signalement ou article introuvable."


class CommunityVersionConflict(CommunityError):
    message = "La version a change. Relire le contenu avant de retenter."


class DuplicateReport(CommunityError):
    message = "Cette version du commentaire a deja ete signalee par ce compte."
