class AdvertisingError(Exception):
    status_code = 409
    message = "Operation incompatible avec cette campagne publicitaire."


class AdvertisingNotFound(AdvertisingError):
    status_code = 404
    message = "Campagne publicitaire ou image introuvable."


class AdvertisingVersionConflict(AdvertisingError):
    message = "La campagne a change. Relire sa version avant de retenter."
