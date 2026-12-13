"""Stable v1 fingerprint of the visible content in one language."""

import hashlib
import json
from typing import Any


def content_fingerprint(snapshot: dict[str, Any], language: str) -> str:
    translation = next(t for t in snapshot["translations"] if t["language"] == language)
    payload = {
        "translation": {k: translation[k] for k in ("slug", "title", "excerpt", "body")},
        "metadata": {
            k: snapshot.get(k)
            for k in (
                "signature",
                "geographic_scope",
                "category",
                "topics",
                "country_code",
                "department_code",
                "locality",
            )
        },
        "media": sorted(
            [
                {
                    k: m.get(k)
                    for k in (
                        "media_id",
                        "position",
                        "is_cover",
                        "alt_text",
                        "caption",
                        "credit",
                        "license",
                    )
                }
                for m in snapshot.get("media", [])
                if m["language"] == language
            ],
            key=lambda m: (m["position"], str(m["media_id"])),
        ),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()
