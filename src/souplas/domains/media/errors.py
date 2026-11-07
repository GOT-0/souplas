class MediaError(Exception):
    status_code = 409
    message = "Operation incompatible avec ce media."


class MediaNotFound(MediaError):
    status_code = 404
    message = "Media introuvable."


class MediaInvalid(MediaError):
    status_code = 422
    message = "Image invalide. Utiliser une image JPEG, PNG ou WebP non animee."


class MediaTooLarge(MediaError):
    status_code = 413
    message = "Image trop volumineuse ou dimensions trop importantes."


class MediaUnavailable(MediaError):
    status_code = 503
    message = "Le fichier du media est temporairement indisponible."
