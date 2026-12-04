import hashlib
import io

from PIL import Image

from souplas.core.config import Settings
from souplas.domains.media.storage import prepare_image


def prepare_avatar(data: bytes, settings: Settings) -> tuple[bytes, str]:
    source = prepare_image(data, settings)
    with Image.open(io.BytesIO(source.data)) as image:
        clean = image.convert("RGB")
        clean.thumbnail((512, 512))
        output = io.BytesIO()
        clean.save(output, format="WEBP", quality=82)
    result = output.getvalue()
    return result, hashlib.sha256(result).hexdigest()
