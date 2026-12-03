"""Encrypted credential storage using Fernet + PBKDF2HMAC."""

from __future__ import annotations

import base64

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models.entities import CredentialEntry

_SALT = b"babloo-vault-v1-salt"


def _build_fernet() -> Fernet:
    settings = get_settings()
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_SALT,
        iterations=100_000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(settings.vault_master_key.encode("utf-8")))
    return Fernet(key)


async def store_secret(
    db: AsyncSession,
    *,
    name: str,
    provider: str,
    plaintext_secret: str,
) -> CredentialEntry:
    """Encrypt and upsert a secret in the database."""
    fernet = _build_fernet()
    encrypted = fernet.encrypt(plaintext_secret.encode("utf-8")).decode("utf-8")

    stmt = select(CredentialEntry).where(CredentialEntry.name == name)
    result = await db.execute(stmt)
    entry = result.scalar_one_or_none()
    if entry is None:
        entry = CredentialEntry(
            name=name,
            provider=provider,
            encrypted_secret=encrypted,
        )
        db.add(entry)
    else:
        entry.provider = provider
        entry.encrypted_secret = encrypted
    await db.commit()
    return entry


async def get_secret(db: AsyncSession, name: str) -> str | None:
    """Decrypt and return a stored secret, or None if not found."""
    stmt = select(CredentialEntry).where(CredentialEntry.name == name)
    result = await db.execute(stmt)
    entry = result.scalar_one_or_none()
    if entry is None:
        return None
    fernet = _build_fernet()
    return fernet.decrypt(entry.encrypted_secret.encode("utf-8")).decode("utf-8")


async def delete_secret(db: AsyncSession, name: str) -> bool:
    """Delete a stored secret by name."""
    stmt = delete(CredentialEntry).where(CredentialEntry.name == name)
    result = await db.execute(stmt)
    await db.commit()
    return (result.rowcount or 0) > 0
