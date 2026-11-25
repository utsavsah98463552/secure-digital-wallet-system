from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from models.wallet import to_money


@dataclass(frozen=True)
class Transaction:
    """Domain entity: a single immutable ledger entry.

    `note` holds the *decrypted* memo and is only populated for parties that are
    authorised to read it (sender or receiver). `encrypted_note` is the at-rest form.
    """
    id: int
    sender_id: int
    receiver_id: int
    amount: Decimal
    transaction_type: str
    timestamp: Optional[str] = None
    encrypted_note: Optional[str] = None
    note: Optional[str] = None
    sender_username: Optional[str] = None
    receiver_username: Optional[str] = None

    @classmethod
    def from_row(cls, row, note=None):
        if row is None:
            return None
        keys = row.keys()
        return cls(
            id=row['id'],
            sender_id=row['sender_id'],
            receiver_id=row['receiver_id'],
            amount=to_money(row['amount']),
            transaction_type=row['transaction_type'],
            timestamp=row['timestamp'],
            encrypted_note=row['encrypted_note'],
            note=note,
            sender_username=row['sender_username'] if 'sender_username' in keys else None,
            receiver_username=row['receiver_username'] if 'receiver_username' in keys else None,
        )

    def direction_for(self, user_id):
        """'deposit', 'sent' or 'received' from the point of view of `user_id`."""
        if self.transaction_type == 'deposit':
            return 'deposit'
        return 'sent' if self.sender_id == user_id else 'received'

    def counterparty_for(self, user_id):
        if self.transaction_type == 'deposit':
            return None
        return self.receiver_username if self.sender_id == user_id else self.sender_username

    def signed_amount_for(self, user_id):
        """Negative for money leaving the user's wallet, positive for money arriving."""
        return -self.amount if self.direction_for(user_id) == 'sent' else self.amount
