import base64
import hashlib
from typing import Literal

from fastapi.responses import HTMLResponse


def action_page(action: Literal["confirm", "unsubscribe"]) -> HTMLResponse:
    label, message = (
        ("Confirmer mon abonnement", "Recevez les prochaines nouvelles de SouPlas.")
        if action == "confirm"
        else ("Me désabonner", "Arrêtez de recevoir la newsletter SouPlas.")
    )
    script = """
const token = window.location.hash.slice(1);
window.history.replaceState(null, '', window.location.pathname);
const button = document.getElementById('action');
const result = document.getElementById('result');
button.disabled = token.length < 20;
if (button.disabled) result.textContent = 'Ouvrez le lien reçu par email.';
button.addEventListener('click', async () => {
    button.disabled = true;
    try {
        const response = await fetch(window.location.pathname, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({token})
        });
        result.textContent = response.ok ? 'Votre demande a été prise en compte.'
            : 'Ce lien est invalide ou expiré. Veuillez utiliser votre dernier email.';
    } catch (_) {
        result.textContent = 'Connexion indisponible. Réessayez dans un instant.';
        button.disabled = false;
    }
});
"""
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode("ascii")
    html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{label} · SouPlas</title>
</head><body><main><h1>SouPlas</h1><h2>{label}</h2><p>{message}</p>
<button type="button" id="action" disabled>{label}</button><p role="status" id="result"></p>
</main><script>{script}</script></body></html>"""
    return HTMLResponse(
        html,
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": f"default-src 'none'; script-src 'sha256-{digest}'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
        },
    )
