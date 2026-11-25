import sqlite3
import uuid
from contextlib import contextmanager

class Database:
    """SQLite Database manager providing connection pooling, ACID transaction handling, and schema initialization."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._uri = False
        self._anchor = None
        if db_path == ':memory:':
            # Week 8 fix: a plain ':memory:' path gives every connection its own
            # empty database, so tables created in init_db() vanished. A named
            # shared-cache in-memory DB is shared by all connections, and the
            # anchor connection keeps it alive for the object's lifetime.
            self.db_path = f'file:wallet-{uuid.uuid4().hex}?mode=memory&cache=shared'
            self._uri = True
            self._anchor = sqlite3.connect(self.db_path, uri=True, check_same_thread=False)
        self.init_db()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10, uri=self._uri)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def get_connection(self):
        """Context manager for SQLite connections with automatic commit/rollback."""
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

    @contextmanager
    def transaction(self):
        """Exclusive-write transaction for financial operations (Week 6).

        `BEGIN IMMEDIATE` takes SQLite's RESERVED lock before the first read, so
        two concurrent transfers cannot both read a balance and then both debit it.
        Competing writers wait up to `timeout` seconds instead of failing at once.
        """
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self):
        """Initializes database schema, relational tables, and foreign-key indexes."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    otp_secret TEXT NOT NULL,
                    last_otp_step INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS wallets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER UNIQUE NOT NULL,
                    balance REAL NOT NULL DEFAULT 0.0 CHECK (balance >= 0),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
            ''')

            cursor.execute('''
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender_id INTEGER NOT NULL,
                    receiver_id INTEGER NOT NULL,
                    amount REAL NOT NULL CHECK (amount > 0),
                    encrypted_note TEXT,
                    transaction_type TEXT NOT NULL DEFAULT 'transfer'
                        CHECK (transaction_type IN ('deposit', 'transfer')),
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (sender_id) REFERENCES users(id),
                    FOREIGN KEY (receiver_id) REFERENCES users(id)
                )
            ''')

            cursor.execute('CREATE INDEX IF NOT EXISTS idx_transactions_sender ON transactions(sender_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_transactions_receiver ON transactions(receiver_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_wallets_user ON wallets(user_id)')

            # Week 5 migration: databases created before the ledger distinguished
            # deposits from transfers receive the new column in place.
            self._ensure_column(cursor, 'transactions', 'transaction_type',
                                "TEXT NOT NULL DEFAULT 'transfer'")
            # Week 8 migration: last accepted TOTP time-step (replay protection).
            self._ensure_column(cursor, 'users', 'last_otp_step', 'INTEGER NOT NULL DEFAULT 0')

    @staticmethod
    def _ensure_column(cursor, table, column, definition):
        """Add `column` to `table` if an older schema version is missing it."""
        existing = {row[1] for row in cursor.execute(f'PRAGMA table_info({table})')}
        if column not in existing:
            cursor.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition}')

    def execute_query(self, query, params=None):
        """Executes a SELECT query safely with parameterized inputs."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            return cursor.fetchall()

    def execute_insert(self, query, params=None):
        """Executes an INSERT statement and returns the last generated row ID."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            return cursor.lastrowid

    def execute_update(self, query, params=None):
        """Executes an UPDATE or DELETE statement and returns the affected row count."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            return cursor.rowcount
