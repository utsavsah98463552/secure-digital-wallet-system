from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal('0.01')


def to_money(value):
    """Convert a stored REAL/float/str value into an exact 2-decimal-place Decimal."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Wallet:
    """Domain entity: the single wallet belonging to a user (1:1 relationship)."""
    id: int
    user_id: int
    balance: Decimal

    @classmethod
    def from_row(cls, row):
        if row is None:
            return None
        return cls(id=row['id'], user_id=row['user_id'], balance=to_money(row['balance']))

    @property
    def formatted_balance(self):
        return f'{self.balance:,.2f}'
