from __future__ import annotations

import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError


MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION = timedelta(minutes=15)
MIN_PASSWORD_LENGTH = 10
_password_hasher = PasswordHasher()


class AuthenticationError(Exception):
    """Base class for expected sign-in and account recovery failures."""


class InvalidCredentials(AuthenticationError):
    pass


class AccountLocked(AuthenticationError):
    def __init__(self, locked_until: datetime) -> None:
        self.locked_until = locked_until
        super().__init__(f"Account is locked until {locked_until.astimezone().strftime('%H:%M')}.")


class AccountDisabled(AuthenticationError):
    pass


class SetupAlreadyComplete(Exception):
    pass


class PasswordPolicyError(ValueError):
    pass


@dataclass(frozen=True)
class Account:
    id: int
    username: str
    role: str
    shop_id: int | None
    must_change_password: bool


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _to_timestamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise PasswordPolicyError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )


def setup_supervisor(
    connection: sqlite3.Connection,
    username: str,
    password: str,
) -> tuple[Account, str]:
    normalized_username = username.strip()
    if not normalized_username:
        raise ValueError("Username cannot be empty.")
    _validate_password(password)

    recovery_code = secrets.token_urlsafe(24)
    with connection:
        if connection.execute(
            "SELECT 1 FROM users WHERE role = 'supervisor' LIMIT 1"
        ).fetchone():
            raise SetupAlreadyComplete("A supervisor account already exists.")

        cursor = connection.execute(
            """
            INSERT INTO users (username, role, password_hash, recovery_code_hash)
            VALUES (?, 'supervisor', ?, ?)
            """,
            (
                normalized_username,
                _password_hasher.hash(password),
                _password_hasher.hash(recovery_code),
            ),
        )
        account_id = cursor.lastrowid

    return Account(account_id, normalized_username, "supervisor", None, False), recovery_code


def create_supervisor_account(
    connection: sqlite3.Connection,
    username: str,
    password: str,
) -> tuple[Account, str]:
    normalized_username = username.strip()
    if not normalized_username:
        raise ValueError("Username cannot be empty.")
    _validate_password(password)

    recovery_code = secrets.token_urlsafe(24)
    with connection:
        cursor = connection.execute(
            """
            INSERT INTO users (username, role, password_hash, recovery_code_hash)
            VALUES (?, 'supervisor', ?, ?)
            """,
            (
                normalized_username,
                _password_hasher.hash(password),
                _password_hasher.hash(recovery_code),
            ),
        )
        account_id = cursor.lastrowid

    return Account(account_id, normalized_username, "supervisor", None, False), recovery_code


def create_subshop_account(
    connection: sqlite3.Connection,
    username: str,
    shop_name: str,
    shop_code: str,
) -> tuple[Account, str]:
    normalized_username = username.strip()
    normalized_shop_name = shop_name.strip()
    normalized_shop_code = shop_code.strip().upper()
    if not normalized_username or not normalized_shop_name or not normalized_shop_code:
        raise ValueError("Username, shop name, and shop code are required.")

    temporary_password = secrets.token_urlsafe(12)
    with connection:
        shop_cursor = connection.execute(
            "INSERT INTO shops (name, shop_code) VALUES (?, ?)",
            (normalized_shop_name, normalized_shop_code),
        )
        shop_id = shop_cursor.lastrowid
        account_cursor = connection.execute(
            """
            INSERT INTO users (username, role, shop_id, password_hash, must_change_password)
            VALUES (?, 'subshop', ?, ?, 1)
            """,
            (
                normalized_username,
                shop_id,
                _password_hasher.hash(temporary_password),
            ),
        )

    account = Account(
        account_cursor.lastrowid,
        normalized_username,
        "subshop",
        shop_id,
        True,
    )
    return account, temporary_password


def reset_subshop_password(connection: sqlite3.Connection, shop_id: int) -> str:
    temporary_password = secrets.token_urlsafe(12)
    with connection:
        row = connection.execute(
            """
            SELECT users.id
            FROM users
            JOIN shops ON shops.id = users.shop_id
            WHERE users.shop_id = ? AND users.role = 'subshop'
              AND users.is_enabled = 1 AND shops.is_enabled = 1
            ORDER BY users.id
            LIMIT 1
            """,
            (shop_id,),
        ).fetchone()
        if row is None:
            raise ValueError("No active sub-shop account is available to reset.")
        connection.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = 1,
                failed_attempts = 0, locked_until = NULL
            WHERE id = ?
            """,
            (_password_hasher.hash(temporary_password), row["id"]),
        )
    return temporary_password


def authenticate(connection: sqlite3.Connection, username: str, password: str) -> Account:
    normalized_username = username.strip()
    failure: AuthenticationError | None = None
    account: Account | None = None
    with connection:
        row = connection.execute(
            """
            SELECT id, username, role, shop_id, password_hash,
                   must_change_password, failed_attempts, locked_until, is_enabled
            FROM users WHERE username = ?
            """,
            (normalized_username,),
        ).fetchone()

        if row is None:
            dummy_hash = _password_hasher.hash("dummy-password")
            try:
                _password_hasher.verify(dummy_hash, password)
            except VerifyMismatchError:
                pass
            failure = InvalidCredentials("Incorrect username or password.")
        elif not row["is_enabled"]:
            failure = AccountDisabled("This account is disabled.")
        elif row["locked_until"]:
            locked_until = _parse_timestamp(row["locked_until"])
            if locked_until > _utc_now():
                failure = AccountLocked(locked_until)
            else:
                row = dict(row)
                row["locked_until"] = None

        if failure is None:
            try:
                valid_password = _password_hasher.verify(row["password_hash"], password)
            except (VerifyMismatchError, InvalidHashError):
                valid_password = False

            if not valid_password:
                attempts = row["failed_attempts"] + 1
                locked_until_value = None
                if attempts >= MAX_FAILED_ATTEMPTS:
                    locked_until_value = _to_timestamp(_utc_now() + LOCKOUT_DURATION)
                connection.execute(
                    """
                    UPDATE users
                    SET failed_attempts = ?, locked_until = ?
                    WHERE id = ?
                    """,
                    (attempts, locked_until_value, row["id"]),
                )
                failure = (
                    AccountLocked(_parse_timestamp(locked_until_value))
                    if locked_until_value
                    else InvalidCredentials("Incorrect username or password.")
                )
            else:
                connection.execute(
                    "UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?",
                    (row["id"],),
                )
                account = Account(
                    row["id"],
                    row["username"],
                    row["role"],
                    row["shop_id"],
                    bool(row["must_change_password"]),
                )

    if failure is not None:
        raise failure
    if account is None:
        raise InvalidCredentials("Incorrect username or password.")
    return account


def change_password(
    connection: sqlite3.Connection,
    account_id: int,
    current_password: str,
    new_password: str,
) -> None:
    _validate_password(new_password)
    with connection:
        row = connection.execute(
            "SELECT password_hash FROM users WHERE id = ? AND is_enabled = 1",
            (account_id,),
        ).fetchone()
        if row is None:
            raise InvalidCredentials("Account is unavailable.")
        try:
            _password_hasher.verify(row["password_hash"], current_password)
        except (VerifyMismatchError, InvalidHashError):
            raise InvalidCredentials("Current password is incorrect.") from None
        connection.execute(
            """
            UPDATE users
            SET password_hash = ?, must_change_password = 0
            WHERE id = ?
            """,
            (_password_hasher.hash(new_password), account_id),
        )


def recover_supervisor_account(
    connection: sqlite3.Connection,
    username: str,
    recovery_code: str,
    new_password: str,
) -> str:
    _validate_password(new_password)
    with connection:
        row = connection.execute(
            """
            SELECT id, recovery_code_hash FROM users
            WHERE username = ? AND role = 'supervisor' AND is_enabled = 1
            """,
            (username.strip(),),
        ).fetchone()
        if row is None or row["recovery_code_hash"] is None:
            raise InvalidCredentials("Recovery details are incorrect.")
        try:
            _password_hasher.verify(row["recovery_code_hash"], recovery_code)
        except (VerifyMismatchError, InvalidHashError):
            raise InvalidCredentials("Recovery details are incorrect.") from None

        replacement_code = secrets.token_urlsafe(24)
        connection.execute(
            """
            UPDATE users
            SET password_hash = ?, recovery_code_hash = ?,
                failed_attempts = 0, locked_until = NULL, must_change_password = 0
            WHERE id = ?
            """,
            (
                _password_hasher.hash(new_password),
                _password_hasher.hash(replacement_code),
                row["id"],
            ),
        )
    return replacement_code
