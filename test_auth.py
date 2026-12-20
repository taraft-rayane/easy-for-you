import sqlite3
import tempfile
import unittest
from pathlib import Path

from auth import (
    AccountLocked,
    InvalidCredentials,
    PasswordPolicyError,
    SetupAlreadyComplete,
    authenticate,
    change_password,
    create_supervisor_account,
    create_subshop_account,
    recover_supervisor_account,
    reset_subshop_password,
    setup_supervisor,
)
from base import initialize_database, open_database


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database_path = initialize_database(
            Path(self.temp_directory.name) / "test.sqlite3"
        )
        self.connection = open_database(self.database_path)
        self.account, self.recovery_code = setup_supervisor(
            self.connection, "manager", "correct-horse-battery"
        )

    def tearDown(self):
        self.connection.close()
        self.temp_directory.cleanup()

    def test_setup_only_creates_one_supervisor(self):
        with self.assertRaises(SetupAlreadyComplete):
            setup_supervisor(self.connection, "another", "correct-horse-battery")

    def test_login_resets_failed_attempts(self):
        with self.assertRaises(InvalidCredentials):
            authenticate(self.connection, "manager", "incorrect")

        account = authenticate(self.connection, "manager", "correct-horse-battery")
        attempts = self.connection.execute(
            "SELECT failed_attempts FROM users WHERE id = ?", (account.id,)
        ).fetchone()[0]

        self.assertEqual(account.role, "supervisor")
        self.assertEqual(attempts, 0)

    def test_fifth_failed_login_locks_account(self):
        for _ in range(4):
            with self.assertRaises(InvalidCredentials):
                authenticate(self.connection, "manager", "incorrect")

        with self.assertRaises(AccountLocked):
            authenticate(self.connection, "manager", "incorrect")
        with self.assertRaises(AccountLocked):
            authenticate(self.connection, "manager", "correct-horse-battery")

    def test_password_change_requires_current_password(self):
        with self.assertRaises(InvalidCredentials):
            change_password(self.connection, self.account.id, "incorrect", "new-long-password")

        change_password(
            self.connection,
            self.account.id,
            "correct-horse-battery",
            "new-long-password",
        )
        self.assertEqual(
            authenticate(self.connection, "manager", "new-long-password").id,
            self.account.id,
        )

    def test_recovery_rotates_recovery_code(self):
        replacement_code = recover_supervisor_account(
            self.connection,
            "manager",
            self.recovery_code,
            "replacement-password",
        )

        with self.assertRaises(InvalidCredentials):
            recover_supervisor_account(
                self.connection,
                "manager",
                self.recovery_code,
                "another-password",
            )

        self.assertNotEqual(replacement_code, self.recovery_code)
        self.assertEqual(
            authenticate(self.connection, "manager", "replacement-password").id,
            self.account.id,
        )

    def test_password_policy_rejects_short_password(self):
        with self.assertRaises(PasswordPolicyError):
            setup_supervisor(self.connection, "manager", "short")

    def test_supervisor_can_create_another_independent_supervisor_account(self):
        second_account, recovery_code = create_supervisor_account(
            self.connection, "assistant-manager", "another-secure-password"
        )




        self.assertEqual(second_account.role, "supervisor")
        self.assertIsNone(second_account.shop_id)
        self.assertEqual(
            authenticate(
                self.connection,
                "assistant-manager",
                "another-secure-password",
            ),
            second_account,
        )
        self.assertEqual(
            authenticate(
                self.connection,
                "manager",
                "correct-horse-battery",
            ),
            self.account,
        )
        self.assertNotEqual(recovery_code, self.recovery_code)

    def test_second_supervisor_account_rejects_duplicate_username_and_short_password(self):
        with self.assertRaises(sqlite3.IntegrityError):
            create_supervisor_account(
                self.connection, "MANAGER", "another-secure-password"
            )
        with self.assertRaises(PasswordPolicyError):
            create_supervisor_account(self.connection, "assistant", "short")

    def test_subshop_account_has_temporary_password_and_forces_change(self):
        account, temporary_password = create_subshop_account(
            self.connection, "shop-user", "Downtown", "dt01"
        )

        self.assertEqual(account.role, "subshop")
        self.assertTrue(account.must_change_password)
        self.assertEqual(
            authenticate(self.connection, "shop-user", temporary_password),
            account,
        )
        change_password(
            self.connection,
            account.id,
            temporary_password,
            "shop-new-password",
        )
        self.assertFalse(
            authenticate(self.connection, "shop-user", "shop-new-password").must_change_password
        )

    def test_subshop_account_creation_rolls_back_duplicate_username(self):
        create_subshop_account(self.connection, "shop-user", "Downtown", "dt01")

        with self.assertRaises(sqlite3.IntegrityError):
            create_subshop_account(self.connection, "shop-user", "Uptown", "ut01")

        shops = self.connection.execute("SELECT COUNT(*) FROM shops").fetchone()[0]
        self.assertEqual(shops, 1)

    def test_reset_subshop_password_requires_change_on_next_sign_in(self):
        account, _ = create_subshop_account(
            self.connection, "shop-user", "Downtown", "dt01"
        )

        temporary_password = reset_subshop_password(self.connection, account.shop_id)
        authenticated = authenticate(self.connection, "shop-user", temporary_password)

        self.assertTrue(authenticated.must_change_password)
        with self.assertRaises(InvalidCredentials):
            authenticate(self.connection, "shop-user", "old-password")


if __name__ == "__main__":
    unittest.main()
