import sqlite3
import tempfile
import unittest
from pathlib import Path

from app import GestionLocationApp
from base import initialize_database, open_database


class DatabaseTests(unittest.TestCase):
    def test_initialization_is_repeatable_and_enables_foreign_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "app.sqlite3"
            initialize_database(database_path)
            initialize_database(database_path)

            connection = open_database(database_path)
            try:
                foreign_keys_enabled = connection.execute(
                    "PRAGMA foreign_keys"
                ).fetchone()[0]
                user_tables = connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
                ).fetchone()
            finally:
                connection.close()

            self.assertEqual(foreign_keys_enabled, 1)
            self.assertIsNotNone(user_tables)

    def test_existing_database_is_backed_up_before_initialization(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "app.sqlite3"
            connection = sqlite3.connect(database_path)
            try:
                connection.execute("CREATE TABLE old_data (value TEXT)")
                connection.execute("INSERT INTO old_data VALUES ('preserved')")
                connection.commit()
            finally:
                connection.close()

            initialize_database(database_path)

            backup_files = list((Path(directory) / "backups").glob("*.sqlite3"))
            self.assertEqual(len(backup_files), 1)
            backup = sqlite3.connect(backup_files[0])
            try:
                value = backup.execute("SELECT value FROM old_data").fetchone()[0]
            finally:
                backup.close()
            self.assertEqual(value, "preserved")

    def test_garment_codes_are_unique_per_shop_and_schema_migrates(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "app.sqlite3"
            initialize_database(database_path)
            connection = open_database(database_path)
            try:
                first_shop = connection.execute(
                    "INSERT INTO shops (name, shop_code) VALUES ('Centre', 'C01')"
                ).lastrowid
                second_shop = connection.execute(
                    "INSERT INTO shops (name, shop_code) VALUES ('Nord', 'N01')"
                ).lastrowid
                garment = (
                    first_shop,
                    "R-060",
                    "Robe de soirée",
                    "Robe",
                    "Rouge",
                    "38",
                    3000,
                    5000,
                )
                connection.execute(
                    """
                    INSERT INTO garments
                        (shop_id, garment_code, model, category, color, size,
                         daily_price, deposit)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    garment,
                )
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        """
                        INSERT INTO garments
                            (shop_id, garment_code, model, category, color, size,
                             daily_price, deposit)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        garment,
                    )
                connection.execute(
                    """
                    INSERT INTO garments
                        (shop_id, garment_code, model, category, color, size,
                         daily_price, deposit)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (second_shop,) + garment[1:],
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM garments").fetchone()[0],
                    2,
                )
            finally:
                connection.close()

    def test_subshop_dashboard_counts_only_its_own_stock(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = initialize_database(Path(directory) / "app.sqlite3")
            connection = open_database(database_path)
            try:
                first_shop = connection.execute(
                    "INSERT INTO shops (name, shop_code) VALUES ('Centre', 'C01')"
                ).lastrowid
                second_shop = connection.execute(
                    "INSERT INTO shops (name, shop_code) VALUES ('Nord', 'N01')"
                ).lastrowid
                for shop_id, code, state in (
                    (first_shop, "C-01", "Disponible"),
                    (first_shop, "C-02", "À nettoyer"),
                    (second_shop, "N-01", "En location"),
                ):
                    connection.execute(
                        """
                        INSERT INTO garments (
                            shop_id, garment_code, model, category, color, size,
                            state, daily_price, deposit
                        ) VALUES (?, ?, 'Robe', 'Robe', 'Bleu', '38', ?, 3000, 5000)
                        """,
                        (shop_id, code, state),
                    )

                app = object.__new__(GestionLocationApp)
                app.connection = connection
                dashboard = app.get_subshop_dashboard_data(first_shop)

                self.assertEqual(dashboard["total"], 2)
                self.assertEqual(dashboard["available"], 1)
                self.assertEqual(dashboard["rented"], 0)
                self.assertEqual(dashboard["cleaning"], 1)
                self.assertEqual(dashboard["unavailable"], 0)
                self.assertEqual(
                    {item["garment_code"] for item in dashboard["recent_garments"]},
                    {"C-01", "C-02"},
                )
            finally:
                connection.close()


if __name__ == "__main__":
    unittest.main()
