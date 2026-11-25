from dataclasses import dataclass, field
from typing import Optional


@dataclass(frozen=True)
class User:
    """Domain entity representing a registered wallet user.

    `password_hash` and `otp_secret` (stored Fernet-encrypted) are excluded from
    `repr()` so credentials never leak into logs or tracebacks.
    """
    id: int
    username: str
    email: str
    password_hash: str = field(repr=False)
    otp_secret: str = field(repr=False)
    created_at: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        """Build a User from a sqlite3.Row (or any mapping) returned by the DB layer."""
        if row is None:
            return None
        return cls(
            id=row['id'],
            username=row['username'],
            email=row['email'],
            password_hash=row['password_hash'],
            otp_secret=row['otp_secret'],
            created_at=row['created_at'],
        )

    def to_public_dict(self):
        """Serialisable view of the user with all credential material removed."""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'created_at': self.created_at,
        }
