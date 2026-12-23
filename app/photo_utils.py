"""Shared secure helpers for parcel photo validation, EXIF stripping, path containment, and deletion."""
import io
import logging
import os
import tempfile
import uuid
import warnings
from typing import Optional, Tuple

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import ParcelPhoto
from app.storage import safe_path_within

logger = logging.getLogger("terralux.photo_utils")

# Correspondance stricte entre format Pillow, extension canonique et type MIME
_FORMAT_METADATA = {
    "JPEG": {"ext": "jpg", "extensions": {".jpg", ".jpeg"}, "media_type": "image/jpeg", "mime_aliases": {"image/jpeg", "image/jpg"}},
    "PNG": {"ext": "png", "extensions": {".png"}, "media_type": "image/png", "mime_aliases": {"image/png"}},
    "WEBP": {"ext": "webp", "extensions": {".webp"}, "media_type": "image/webp", "mime_aliases": {"image/webp"}},
}

# Extensions exécutables ou actives interdites même en double extension (ex: evil.php.png)
_DANGEROUS_EXTENSIONS = {
    ".php", ".phtml", ".phar", ".asp", ".aspx", ".jsp", ".cgi", ".pl",
    ".py", ".rb", ".sh", ".bash", ".bat", ".cmd", ".ps1", ".exe", ".dll",
    ".js", ".mjs", ".cjs", ".ts", ".html", ".htm", ".xhtml", ".svg", ".xml",
}


def _detect_magic_format(data: bytes) -> Optional[str]:
    """Détecte le format réel d'une image par signature magique."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _allowed_formats() -> set[str]:
    return {fmt.upper() for fmt in settings.ALLOWED_IMAGE_FORMATS if fmt.upper() in _FORMAT_METADATA}


def _validate_filename_extension(filename: Optional[str]) -> Optional[str]:
    """Valide les extensions d'un nom de fichier utilisateur (défense en profondeur).

    Le nom d'origine n'est jamais utilisé pour le stockage disque.
    """
    if not filename:
        return None
    base = os.path.basename(filename.replace("\\", "/")).strip()
    if not base:
        return None

    parts = base.lower().split(".")
    if len(parts) < 2:
        return None

    # Refuser toute extension intermédiaire ou finale dangereuse (ex: shell.php.png)
    for part in parts[1:]:
        if f".{part}" in _DANGEROUS_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail="Nom de fichier refusé : extension potentiellement dangereuse détectée.",
            )

    final_ext = f".{parts[-1]}"
    allowed_exts = set()
    for fmt in _allowed_formats():
        allowed_exts.update(_FORMAT_METADATA[fmt]["extensions"])

    if final_ext not in allowed_exts:
        accepted = ", ".join(sorted(allowed_exts))
        raise HTTPException(
            status_code=415,
            detail=f"Extension de fichier non autorisée ({final_ext}). Formats acceptés : {accepted}.",
        )
    return final_ext


def _validate_declared_mime(content_type: Optional[str]) -> Optional[str]:
    """Contrôle le type MIME déclaré lorsqu'il est fourni."""
    if not content_type:
        return None
    normalized = content_type.split(";", 1)[0].strip().lower()
    if not normalized or normalized == "application/octet-stream":
        return None

    allowed_mimes = set()
    for fmt in _allowed_formats():
        allowed_mimes.update(_FORMAT_METADATA[fmt]["mime_aliases"])

    if normalized not in allowed_mimes:
        accepted = ", ".join(sorted(allowed_mimes))
        raise HTTPException(
            status_code=415,
            detail=f"Type MIME non autorisé ({normalized}). Formats acceptés : {accepted}.",
        )
    return normalized


async def read_upload_limited(
    upload: UploadFile,
    max_bytes: Optional[int] = None,
    chunk_size: Optional[int] = None,
) -> bytes:
    """Lit un UploadFile par blocs et interrompt immédiatement si la taille dépasse la limite."""
    limit = max_bytes if max_bytes is not None else settings.MAX_UPLOAD_SIZE_BYTES
    step = chunk_size if chunk_size is not None else settings.UPLOAD_CHUNK_SIZE_BYTES

    chunks = []
    total = 0
    while True:
        chunk = await upload.read(step)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            limit_mb = round(limit / (1024 * 1024), 2)
            raise HTTPException(
                status_code=413,
                detail=f"Fichier trop volumineux. Taille maximale autorisée : {limit_mb} Mo.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _strip_metadata_copy(img: Image.Image, target_format: str) -> Image.Image:
    """Copie uniquement les pixels (après correction d'orientation EXIF) sans métadonnées."""
    oriented = ImageOps.exif_transpose(img)
    if target_format == "JPEG":
        if oriented.mode in ("RGBA", "LA") or (oriented.mode == "P" and "transparency" in oriented.info):
            rgba = oriented.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.split()[3])
            working = background
        elif oriented.mode not in ("RGB", "L"):
            working = oriented.convert("RGB")
        else:
            working = oriented
    else:
        if oriented.mode == "P":
            working = oriented.convert("RGBA" if "transparency" in oriented.info else "RGB")
        elif oriented.mode not in ("RGB", "RGBA", "L", "LA"):
            working = oriented.convert("RGBA" if "A" in oriented.getbands() else "RGB")
        else:
            working = oriented

    # Reconstruction pixel pure pour supprimer toute donnée EXIF, GPS, XMP, commentaire ou charge polyglotte
    clean = Image.frombytes(working.mode, working.size, working.tobytes())
    return clean


def validate_and_sanitize_image(
    data: bytes,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    max_pixels: Optional[int] = None,
) -> Tuple[bytes, str, str]:
    """Valide une image (extension, MIME, signature magique, pixels, décodage Pillow)
    et la ré-encode proprement sans métadonnées EXIF tout en préservant la qualité visuelle.

    Retourne : ``(sanitized_bytes, canonical_ext, media_type)``.
    """
    if not data:
        raise HTTPException(status_code=400, detail="Le fichier image est vide.")

    if len(data) > settings.MAX_UPLOAD_SIZE_BYTES:
        limit_mb = round(settings.MAX_UPLOAD_SIZE_BYTES / (1024 * 1024), 2)
        raise HTTPException(
            status_code=413,
            detail=f"Fichier trop volumineux. Taille maximale autorisée : {limit_mb} Mo.",
        )

    declared_ext = _validate_filename_extension(filename)
    declared_mime = _validate_declared_mime(content_type)

    allowed = _allowed_formats()
    magic_fmt = _detect_magic_format(data)
    if not magic_fmt or magic_fmt not in allowed:
        accepted = ", ".join(sorted(allowed))
        raise HTTPException(
            status_code=415,
            detail=f"Signature de fichier image invalide ou non prise en charge. Formats acceptés : {accepted}.",
        )

    pixel_limit = max_pixels if max_pixels is not None else settings.MAX_IMAGE_PIXELS
    previous_max_pixels = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = pixel_limit

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            # Passe 1 : vérification structurelle avant décodage complet
            with Image.open(io.BytesIO(data)) as verify_img:
                detected_fmt = (verify_img.format or "").upper()
                width, height = verify_img.size
                if width <= 0 or height <= 0:
                    raise HTTPException(status_code=400, detail="Dimensions d'image invalides.")
                if width * height > pixel_limit:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Résolution d'image excessive ({width}x{height}). Limite maximale : {pixel_limit} pixels.",
                    )
                if detected_fmt not in allowed or detected_fmt != magic_fmt:
                    raise HTTPException(
                        status_code=415,
                        detail="Incohérence entre le contenu réel et le format d'image attendu.",
                    )
                verify_img.verify()

            meta = _FORMAT_METADATA[detected_fmt]
            if declared_ext and declared_ext not in meta["extensions"]:
                raise HTTPException(
                    status_code=415,
                    detail="Incohérence entre l'extension du fichier et le format d'image réel.",
                )
            if declared_mime and declared_mime not in meta["mime_aliases"]:
                raise HTTPException(
                    status_code=415,
                    detail="Incohérence entre le type MIME déclaré et le format d'image réel.",
                )

            # Passe 2 : décodage intégral, transposition d'orientation et ré-encodage haute qualité sans EXIF
            with Image.open(io.BytesIO(data)) as decode_img:
                decode_img.load()
                clean = _strip_metadata_copy(decode_img, detected_fmt)

                output = io.BytesIO()
                if detected_fmt == "JPEG":
                    clean.save(
                        output,
                        format="JPEG",
                        quality=settings.IMAGE_REENCODE_QUALITY,
                        subsampling=0,
                        optimize=True,
                    )
                elif detected_fmt == "PNG":
                    clean.save(output, format="PNG", optimize=True)
                elif detected_fmt == "WEBP":
                    clean.save(
                        output,
                        format="WEBP",
                        quality=settings.IMAGE_REENCODE_QUALITY,
                        method=4,
                    )
                else:
                    raise HTTPException(status_code=415, detail="Format d'image non pris en charge.")

                sanitized_bytes = output.getvalue()
                return sanitized_bytes, meta["ext"], meta["media_type"]

    except HTTPException:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(
            status_code=400,
            detail=f"Image refusée : résolution supérieure à la limite autorisée ({pixel_limit} pixels).",
        )
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        logger.warning("Invalid image upload rejected: %s", exc)
        raise HTTPException(status_code=400, detail="Fichier image corrompu ou invalide.")
    finally:
        Image.MAX_IMAGE_PIXELS = previous_max_pixels


def safe_photo_path(raw_path: Optional[str]) -> Optional[str]:
    """Resolves a photo path and ensures it stays strictly inside UPLOAD_DIR (never UPLOAD_DIR itself)."""
    return safe_path_within(raw_path, settings.UPLOAD_DIR)


def detect_media_type(file_path: str) -> str:
    """Retourne le type MIME strictement dérivé de la liste blanche d'extensions autorisées."""
    ext = os.path.splitext(file_path)[1].lower()
    for meta in _FORMAT_METADATA.values():
        if ext in meta["extensions"]:
            return meta["media_type"]
    return "application/octet-stream"


def save_sanitized_photo(sanitized_bytes: bytes, canonical_ext: str) -> str:
    """Écrit de manière atomique une image validée sous un nom UUID généré côté serveur."""
    ext = (canonical_ext or "").lower().lstrip(".")
    valid_exts = {meta["ext"] for meta in _FORMAT_METADATA.values()}
    if ext not in valid_exts:
        raise ValueError(f"Unsupported canonical extension: {canonical_ext}")

    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    server_filename = f"{uuid.uuid4().hex}.{ext}"
    target_path = os.path.join(settings.UPLOAD_DIR, server_filename)
    verified_target = safe_photo_path(target_path)
    if not verified_target:
        raise RuntimeError("Computed upload destination escaped UPLOAD_DIR.")

    upload_root = os.path.realpath(settings.UPLOAD_DIR)
    fd, tmp_path = tempfile.mkstemp(dir=upload_root, prefix=".upload_", suffix=f".{ext}")
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(sanitized_bytes)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, verified_target)
        return verified_target
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def delete_parcel_photo_records_and_files(parcel_id: str, db: Session) -> Tuple[int, int]:
    """Deletes ParcelPhoto DB rows belonging to parcel_id and removes physical files safely."""
    photos = db.query(ParcelPhoto).filter(ParcelPhoto.parcel_id == parcel_id).all()
    deleted_count = 0
    freed_bytes = 0
    for photo in photos:
        if photo.parcel_id != parcel_id:
            continue
        safe_path = safe_photo_path(photo.path)
        if safe_path and os.path.isfile(safe_path):
            try:
                freed_bytes += os.path.getsize(safe_path)
                os.remove(safe_path)
            except OSError as exc:
                logger.warning("Failed to remove photo file %s: %s", safe_path, exc)
        db.delete(photo)
        deleted_count += 1
    return deleted_count, freed_bytes
