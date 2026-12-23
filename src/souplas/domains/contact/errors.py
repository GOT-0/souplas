class ContactError(Exception):
    status_code = 409
    message = "Cette demande est en conflit avec la version enregistrée."


class ContactNotFound(ContactError):
    status_code = 404
    message = "Message ou référence publique introuvable."
