import hashlib
import io
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from souplas.core.config import Settings
from souplas.domains.media.errors import MediaInvalid, MediaTooLarge, MediaUnavailable


@dataclass(frozen=True)
class PreparedImage:
    data: bytes
    content_type: str
    extension: str
    width: int
    height: int
    sha256: str


def prepare_image(data: bytes, settings: Settings) -> PreparedImage:
    if not data:
        raise MediaInvalid()
    if len(data) > settings.media_max_bytes:
        raise MediaTooLarge()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
                if image.width * image.height > settings.media_max_pixels:
                    raise MediaTooLarge()
                if getattr(image, "n_frames", 1) != 1:
                    raise MediaInvalid()
                original_format = image.format
                image.verify()
            with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
                oriented = ImageOps.exif_transpose(image)
                mode = "RGB" if original_format == "JPEG" else "RGBA"
                # A new image contains pixels only: no GPS, EXIF, comments or ICC/XMP.
                with Image.new(mode, oriented.size) as clean:
                    clean.paste(oriented.convert(mode))
                    output = io.BytesIO()
                    image_format = original_format or "PNG"
                    clean.save(output, format=image_format)
                    result = output.getvalue()
                    if len(result) > settings.media_max_bytes:
                        raise MediaTooLarge()
                    content_type, extension = {
                        "JPEG": ("image/jpeg", "jpg"),
                        "PNG": ("image/png", "png"),
                        "WEBP": ("image/webp", "webp"),
                    }[image_format]
                    return PreparedImage(
                        result,
                        content_type,
                        extension,
                        clean.width,
                        clean.height,
                        hashlib.sha256(result).hexdigest(),
                    )
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise MediaTooLarge() from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise MediaInvalid() from exc


class LocalMediaStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def path(self, key: str) -> Path:
        try:
            name, extension = key.split(".")
            if uuid.UUID(hex=name).hex != name or extension not in ("jpg", "png", "webp"):
                raise ValueError()
            target = self.root / key
            if target.is_symlink() or target.resolve().parent != self.root:
                raise ValueError()
            return target
        except ValueError as exc:
            raise MediaUnavailable() from exc

    def write(self, key: str, data: bytes) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.path(key)
        try:
            with path.open("xb") as output:
                output.write(data)
        except FileExistsError as exc:
            raise MediaUnavailable() from exc
        except OSError as exc:
            path.unlink(missing_ok=True)
            raise MediaUnavailable() from exc

    def remove_failed_upload(self, key: str) -> None:
        # Used only for the unique file created by an upload whose DB transaction failed.
        self.path(key).unlink(missing_ok=True)

    def read(self, key: str, sha256: str, size_bytes: int) -> bytes:
        try:
            with self.path(key).open("rb") as source:
                data = source.read(size_bytes + 1)
            if len(data) != size_bytes or hashlib.sha256(data).hexdigest() != sha256:
                raise MediaUnavailable()
            return data
        except OSError as exc:
            raise MediaUnavailable() from exc
