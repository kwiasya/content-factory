"""Local raster artwork embedded in self-contained Toon timelines."""

import base64
from pathlib import Path


def image_data_url(src: str, base: Path) -> str:
    """Read PNG, JPEG or WebP artwork relative to the episode, never from the network.

    Embedding the bytes makes render caches sensitive to an artwork change even
    when its filename stays the same, and keeps exported timelines portable.
    """
    path = base / src
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError(f"{src}: want PNG, JPEG or WebP image artwork")
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
