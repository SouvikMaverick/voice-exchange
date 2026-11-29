import io
import secrets
import struct
from pathlib import Path

from PIL import Image

from ..config import settings

Image.MAX_IMAGE_PIXELS = 40_000_000

IMAGE_MIMES = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
VIDEO_MIMES = {"mp4": "video/mp4", "webm": "video/webm"}


class MediaError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


class LocalStorage:
    """Filesystem storage. Swap this class for S3/GCS later; callers only use keys."""

    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, data: bytes, ext: str, subdir: str = "") -> str:
        key = f"{subdir + '/' if subdir else ''}{secrets.token_hex(16)}.{ext}"
        path = self.path_for(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def path_for(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise MediaError("Invalid storage key", 400)
        return path

    def read(self, key: str) -> bytes:
        return self.path_for(key).read_bytes()

    def delete(self, key: str | None) -> None:
        if not key:
            return
        try:
            self.path_for(key).unlink(missing_ok=True)
        except (MediaError, OSError):
            pass


storage = LocalStorage(settings.upload_dir)


def sniff(data: bytes) -> tuple[str, str]:
    """Identify (media_type, subtype) from file signature, ignoring client-declared MIME."""
    if data[:3] == b"\xff\xd8\xff":
        return "image", "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image", "webp"
    if data[4:8] == b"ftyp":
        return "video", "mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "video", "webm"
    raise MediaError("Unsupported file type. Use JPEG, PNG, WebP, MP4 or WebM.", 415)


def read_limited(fileobj, max_bytes: int) -> bytes:
    data = fileobj.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise MediaError(f"File too large (limit {max_bytes // (1024 * 1024)} MB)", 413)
    if not data:
        raise MediaError("Empty file", 400)
    return data


def process_image(data: bytes, max_side: int = 1600) -> tuple[bytes, bytes, int, int]:
    """Re-encode (strips metadata) and build a thumbnail. Returns (image, thumb, width, height)."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise MediaError("Image could not be read", 422) from exc
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    main = io.BytesIO()
    img.save(main, "JPEG", quality=85)
    thumb_img = img.copy()
    thumb_img.thumbnail((480, 480))
    thumb = io.BytesIO()
    thumb_img.save(thumb, "JPEG", quality=75)
    return main.getvalue(), thumb.getvalue(), img.width, img.height


def mp4_duration_seconds(data: bytes) -> float | None:
    """Read duration from the MP4/MOV 'mvhd' box without FFmpeg."""

    def boxes(buf: bytes, start: int, end: int):
        pos = start
        while pos + 8 <= end:
            size, kind = struct.unpack(">I4s", buf[pos : pos + 8])
            header = 8
            if size == 1 and pos + 16 <= end:
                size = struct.unpack(">Q", buf[pos + 8 : pos + 16])[0]
                header = 16
            elif size == 0:
                size = end - pos
            if size < header:
                return
            yield kind, pos + header, min(pos + size, end)
            pos += size

    try:
        for kind, s, e in boxes(data, 0, len(data)):
            if kind != b"moov":
                continue
            for k2, s2, _ in boxes(data, s, e):
                if k2 == b"mvhd":
                    version = data[s2]
                    if version == 1:
                        timescale, duration = struct.unpack(">IQ", data[s2 + 20 : s2 + 32])
                    else:
                        timescale, duration = struct.unpack(">II", data[s2 + 12 : s2 + 20])
                    return duration / timescale if timescale else None
    except (struct.error, IndexError):
        return None
    return None


def prepare_frame(data: bytes) -> bytes:
    """Validate and shrink a client-extracted video frame."""
    kind, _ = sniff(data)
    if kind != "image":
        raise MediaError("Frame must be an image", 415)
    main, _, _, _ = process_image(data, 768)
    return main
