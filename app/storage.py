"""StorageBackend abstraction for durable files (photos, passport PDFs, backtest reports).

- ``LocalStorageBackend``: default functional backend for development and tests,
  with strict path containment and atomic writes.
- ``S3CompatibleStorageBackend``: interface prepared for future MinIO / Scaleway /
  Exoscale / R2 / AWS S3 integration (lazy optional ``boto3`` import — no cloud
  service is activated by default).
"""
from __future__ import annotations

import logging
import os
import tempfile
from abc import ABC, abstractmethod
from typing import Optional

from app.config import settings

logger = logging.getLogger("terralux.storage")


def normalize_object_key(raw_key: str) -> str:
    """Validates and normalizes a logical storage key (prevents path traversal)."""
    if not raw_key or "\x00" in raw_key:
        raise ValueError("Invalid storage key: empty or contains NUL byte.")
    normalized = raw_key.replace("\\", "/").lstrip("/")
    parts = [p for p in normalized.split("/") if p]
    if not parts or any(part in (".", "..") for part in parts):
        raise ValueError(f"Invalid storage key (path traversal rejected): {raw_key!r}")
    return "/".join(parts)


def safe_path_within(raw_path: Optional[str], root_dir: str) -> Optional[str]:
    """Resolves a path and confirms it lies strictly inside root_dir (never root_dir itself)."""
    if not raw_path or "\x00" in raw_path:
        return None
    resolved_root = os.path.realpath(root_dir)
    resolved_target = os.path.realpath(raw_path)
    if resolved_target == resolved_root:
        return None
    try:
        if os.path.commonpath([resolved_root, resolved_target]) == resolved_root:
            return resolved_target
    except ValueError:
        return None
    return None


class StorageBackend(ABC):
    """Unified interface for local and S3-compatible object storage."""

    backend_name: str = "base"

    @abstractmethod
    def put_bytes(self, key: str, data: bytes, content_type: Optional[str] = None) -> str:
        """Persists raw bytes under ``key`` and returns the stored reference/path."""

    @abstractmethod
    def get_bytes(self, key: str) -> bytes:
        """Reads raw bytes stored under ``key``."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Returns True if ``key`` exists in the backend."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Deletes ``key`` if present; returns True if an object was removed."""

    def resolve_local_path(self, key: str) -> Optional[str]:
        """Returns a verified local filesystem path when backed by local disk, else None."""
        return None


class LocalStorageBackend(StorageBackend):
    """Filesystem-backed storage strictly confined inside ``root_dir``."""

    backend_name: str = "local"

    def __init__(self, root_dir: str) -> None:
        self.root_dir = os.path.realpath(root_dir)

    def _target_for_key(self, key: str) -> str:
        clean_key = normalize_object_key(key)
        candidate = os.path.join(self.root_dir, *clean_key.split("/"))
        verified = safe_path_within(candidate, self.root_dir)
        if not verified:
            raise ValueError(f"Storage key escaped root directory: {key!r}")
        return verified

    def resolve_local_path(self, key: str) -> Optional[str]:
        try:
            return self._target_for_key(key)
        except ValueError:
            return None

    def put_bytes(self, key: str, data: bytes, content_type: Optional[str] = None) -> str:
        target = self._target_for_key(key)
        parent = os.path.dirname(target)
        os.makedirs(parent, exist_ok=True)
        suffix = os.path.splitext(target)[1]
        fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".tmp_", suffix=suffix)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
            return target
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise

    def get_bytes(self, key: str) -> bytes:
        target = self._target_for_key(key)
        with open(target, "rb") as handle:
            return handle.read()

    def exists(self, key: str) -> bool:
        target = self._target_for_key(key)
        return os.path.isfile(target)

    def delete(self, key: str) -> bool:
        target = self._target_for_key(key)
        if not os.path.isfile(target):
            return False
        os.remove(target)
        return True


class S3CompatibleStorageBackend(StorageBackend):
    """S3/MinIO-compatible storage backend (prepared interface, inactive by default).

    To activate later:
    1. Install ``boto3``.
    2. Set ``STORAGE_BACKEND=s3``, ``S3_BUCKET``, ``S3_ENDPOINT_URL`` (for MinIO/Scaleway/Exoscale/R2),
       ``S3_ACCESS_KEY`` and ``S3_SECRET_KEY``.
    """

    backend_name: str = "s3"

    def __init__(
        self,
        bucket: Optional[str],
        prefix: str = "terralux",
        endpoint_url: Optional[str] = None,
        region_name: str = "eu-central-1",
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        client=None,
    ) -> None:
        if not bucket:
            raise ValueError("S3_BUCKET must be configured when STORAGE_BACKEND='s3'.")
        self.bucket = bucket
        self.prefix = normalize_object_key(prefix) if prefix else ""
        self.endpoint_url = endpoint_url
        self.region_name = region_name
        self._access_key = access_key
        self._secret_key = secret_key
        self._client = client

    def _get_client(self):
        if self._client is not None:
            return self._client
        try:
            import boto3  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "Le package 'boto3' est requis pour STORAGE_BACKEND='s3'. "
                "Installez-le ou conservez STORAGE_BACKEND='local'."
            ) from exc
        if not self._access_key or not self._secret_key:
            raise RuntimeError("S3_ACCESS_KEY et S3_SECRET_KEY doivent être définis pour STORAGE_BACKEND='s3'.")
        self._client = boto3.client(
            "s3",
            endpoint_url=self.endpoint_url,
            region_name=self.region_name,
            aws_access_key_id=self._access_key,
            aws_secret_access_key=self._secret_key,
        )
        return self._client

    def _object_key(self, key: str) -> str:
        clean = normalize_object_key(key)
        return f"{self.prefix}/{clean}" if self.prefix else clean

    def put_bytes(self, key: str, data: bytes, content_type: Optional[str] = None) -> str:
        obj_key = self._object_key(key)
        params = {"Bucket": self.bucket, "Key": obj_key, "Body": data}
        if content_type:
            params["ContentType"] = content_type
        self._get_client().put_object(**params)
        return f"s3://{self.bucket}/{obj_key}"

    def get_bytes(self, key: str) -> bytes:
        obj_key = self._object_key(key)
        resp = self._get_client().get_object(Bucket=self.bucket, Key=obj_key)
        return resp["Body"].read()

    def exists(self, key: str) -> bool:
        obj_key = self._object_key(key)
        try:
            self._get_client().head_object(Bucket=self.bucket, Key=obj_key)
            return True
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            if code in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def delete(self, key: str) -> bool:
        obj_key = self._object_key(key)
        if not self.exists(key):
            return False
        self._get_client().delete_object(Bucket=self.bucket, Key=obj_key)
        return True


def get_storage_backend(namespace: str = "uploads") -> StorageBackend:
    """Factory returning the configured storage backend for a logical namespace."""
    ns_roots = {
        "uploads": settings.UPLOAD_DIR,
        "reports": settings.REPORTS_DIR,
        "passports": settings.PASSPORTS_DIR,
    }
    if namespace not in ns_roots:
        raise ValueError(f"Unknown storage namespace: {namespace!r}")

    if settings.STORAGE_BACKEND == "s3":
        prefix = f"{settings.S3_KEY_PREFIX}/{namespace}".strip("/")
        return S3CompatibleStorageBackend(
            bucket=settings.S3_BUCKET,
            prefix=prefix,
            endpoint_url=settings.S3_ENDPOINT_URL,
            region_name=settings.S3_REGION,
            access_key=settings.S3_ACCESS_KEY,
            secret_key=settings.S3_SECRET_KEY,
        )

    return LocalStorageBackend(ns_roots[namespace])
