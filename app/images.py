MAX_LOGO_BYTES = 1_048_576  # 1 MB


def detect_image_type(data: bytes) -> str | None:
    """The image type from the file's own signature. File names and declared types are ignored."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None
