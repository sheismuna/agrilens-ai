"""Bound and normalize images; this does not establish crop or disease identity."""

import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 12_000_000
MAX_IMAGE_EDGE = 8192
ALLOWED_MIME_FORMATS = {
    "image/jpeg": "JPEG", "image/jpg": "JPEG", "image/png": "PNG",
}


class InvalidImage(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def prepare_image(contents: bytes, content_type: str) -> bytes:
    """Verify actual format and dimensions before decoding, strip EXIF, emit JPEG."""
    if len(contents) > MAX_UPLOAD_BYTES:
        raise InvalidImage("Image exceeds the 8 MiB upload limit.", 413)
    expected_format = ALLOWED_MIME_FORMATS.get(content_type)
    if expected_format is None:
        raise InvalidImage("Please upload a JPG or PNG image.", 415)
    if not contents:
        raise InvalidImage("Image file is empty.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(contents)) as image:
                if image.format != expected_format:
                    raise InvalidImage("Image contents do not match the declared JPG/PNG format.")
                width, height = image.size
                if width * height > MAX_IMAGE_PIXELS or max(width, height) > MAX_IMAGE_EDGE:
                    raise InvalidImage("Image dimensions exceed the supported limit.", 413)
                if getattr(image, "n_frames", 1) != 1:
                    raise InvalidImage("Please upload a single, non-animated leaf photo.")
                image.verify()
            with Image.open(io.BytesIO(contents)) as image:
                oriented = ImageOps.exif_transpose(image)
                rgb = oriented.convert("RGB")
                # A fresh image prevents source EXIF, GPS and other metadata retention.
                clean = Image.new("RGB", rgb.size)
                clean.paste(rgb)
                output = io.BytesIO()
                clean.save(output, format="JPEG", quality=90)
                normalized = output.getvalue()
                if len(normalized) > MAX_UPLOAD_BYTES:
                    raise InvalidImage("Normalized image exceeds the supported limit.", 413)
                return normalized
    except InvalidImage:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InvalidImage("Image dimensions exceed the supported limit.", 413) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise InvalidImage("Could not read image file.") from exc
