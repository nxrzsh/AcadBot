from fastapi import HTTPException, UploadFile, status


async def read_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Reads an uploaded file, refusing anything over max_bytes without loading all of it."""
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"The file is larger than {max_bytes // (1024 * 1024)} MB.",
        )
    return data


def clean_file_name(name: str | None) -> str:
    """The name is shown in the admin overview, so keep it short, printable and path-free."""
    base = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(ch for ch in base if ch.isprintable())[:200] or "upload"
