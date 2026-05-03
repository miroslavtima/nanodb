import os
import sys
import shutil
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from nanopydb import NanoConnection
from nanopydb.errors import (
    NoDatabaseSelectedError,
    DatabaseNotFoundError,
    DatabaseAlreadyExistsError,
    TableNotFoundError,
    TableAlreadyExistsError,
    ColumnError,
)

TEST_DIR = os.path.join(os.path.dirname(__file__), '_test_data')


@pytest.fixture(autouse=True)
def clean_test_dir():
    """Fresh data directory for every test."""
    if os.path.exists(TEST_DIR):
        shutil.rmtree(TEST_DIR)
    yield
    if os.path.exists(TEST_DIR):
        shutil.rmtree(TEST_DIR)


@pytest.fixture
def conn():
    return NanoConnection(data_dir=TEST_DIR)


@pytest.fixture
def school_conn(conn):
    """Connection with a 'school' database and 'students' table ready to use."""
    conn.execute("CREATE DATABASE school")
    conn.execute("USE school")
    conn.execute("CREATE TABLE students (id INT, name VARCHAR(255), grade FLOAT)")
    return conn


# ──────────────────────────────────────────────────────────────
# Database management
# ──────────────────────────────────────────────────────────────

class TestDatabaseManagement:
    def test_create_and_use_database(self, conn):
        conn.execute("CREATE DATABASE mydb")
        conn.execute("USE mydb")
        assert conn.current_database == "mydb"

    def test_create_database_twice_raises(self, conn):
        conn.execute("CREATE DATABASE mydb")
        with pytest.raises(DatabaseAlreadyExistsError):
            conn.execute("CREATE DATABASE mydb")

    def test_use_nonexistent_database_raises(self, conn):
        with pytest.raises(DatabaseNotFoundError):
            conn.execute("USE ghost")

    def test_drop_database(self, conn):
        conn.execute("CREATE DATABASE mydb")
        conn.execute("DROP DATABASE mydb")
        with pytest.raises(DatabaseNotFoundError):
            conn.execute("USE mydb")

    def test_drop_database_if_exists(self, conn):
        conn.execute("DROP DATABASE IF EXISTS ghost")  # should not raise

    def test_no_database_selected_raises(self, conn):
        with pytest.raises(NoDatabaseSelectedError):
            conn.execute("CREATE TABLE t (id INT)")


# ──────────────────────────────────────────────────────────────
# Table management
# ──────────────────────────────────────────────────────────────

class TestTableManagement:
    def test_create_table(self, school_conn):
        # Table already created in fixture — just verify no error on select
        rows = school_conn.execute("SELECT * FROM students")
        assert rows == []

    def test_create_table_twice_raises(self, school_conn):
        with pytest.raises(TableAlreadyExistsError):
            school_conn.execute("CREATE TABLE students (id INT)")

    def test_drop_table(self, school_conn):
        school_conn.execute("DROP TABLE students")
        with pytest.raises(TableNotFoundError):
            school_conn.execute("SELECT * FROM students")

    def test_drop_table_if_exists(self, school_conn):
        school_conn.execute("DROP TABLE IF EXISTS ghost")  # should not raise

    def test_select_nonexistent_table_raises(self, school_conn):
        with pytest.raises(TableNotFoundError):
            school_conn.execute("SELECT * FROM ghost")


# ──────────────────────────────────────────────────────────────
# INSERT
# ──────────────────────────────────────────────────────────────

class TestInsert:
    def test_insert_positional(self, school_conn):
        row = school_conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
        assert row == {'id': 1, 'name': 'Alice', 'grade': 9.5}

    def test_insert_named_columns(self, school_conn):
        row = school_conn.execute(
            "INSERT INTO students (id, name, grade) VALUES (2, 'Bob', 7.0)"
        )
        assert row == {'id': 2, 'name': 'Bob', 'grade': 7.0}

    def test_insert_wrong_column_count_raises(self, school_conn):
        with pytest.raises(ColumnError):
            school_conn.execute("INSERT INTO students VALUES (1, 'Alice')")

    def test_insert_unknown_column_raises(self, school_conn):
        with pytest.raises(ColumnError):
            school_conn.execute(
                "INSERT INTO students (id, ghost) VALUES (1, 'x')"
            )

    def test_insert_type_coercion(self, school_conn):
        # grade is FLOAT — inserting an int string should be stored as float
        row = school_conn.execute("INSERT INTO students VALUES (3, 'Carol', 8)")
        assert isinstance(row['grade'], float)


# ──────────────────────────────────────────────────────────────
# SELECT
# ──────────────────────────────────────────────────────────────

class TestSelect:
    @pytest.fixture(autouse=True)
    def seed(self, school_conn):
        self.conn = school_conn
        school_conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
        school_conn.execute("INSERT INTO students VALUES (2, 'Bob', 7.0)")
        school_conn.execute("INSERT INTO students VALUES (3, 'Carol', 8.5)")

    def test_select_all(self):
        rows = self.conn.execute("SELECT * FROM students")
        assert len(rows) == 3

    def test_select_columns(self):
        rows = self.conn.execute("SELECT id, name FROM students")
        assert rows[0] == {'id': 1, 'name': 'Alice'}

    def test_select_where_equals(self):
        rows = self.conn.execute("SELECT * FROM students WHERE id = 2")
        assert len(rows) == 1
        assert rows[0]['name'] == 'Bob'

    def test_select_where_greater_than(self):
        rows = self.conn.execute("SELECT * FROM students WHERE grade > 8.0")
        assert len(rows) == 2

    def test_select_where_and(self):
        rows = self.conn.execute("SELECT * FROM students WHERE grade > 7.0 AND grade < 9.0")
        assert len(rows) == 1
        assert rows[0]['name'] == 'Carol'

    def test_select_order_by_asc(self):
        rows = self.conn.execute("SELECT * FROM students ORDER BY grade ASC")
        assert [r['name'] for r in rows] == ['Bob', 'Carol', 'Alice']

    def test_select_order_by_desc(self):
        rows = self.conn.execute("SELECT * FROM students ORDER BY grade DESC")
        assert rows[0]['name'] == 'Alice'

    def test_select_limit(self):
        rows = self.conn.execute("SELECT * FROM students LIMIT 2")
        assert len(rows) == 2

    def test_select_distinct(self):
        self.conn.execute("INSERT INTO students VALUES (4, 'Alice', 6.0)")
        rows = self.conn.execute("SELECT DISTINCT name FROM students")
        names = [r['name'] for r in rows]
        assert names.count('Alice') == 1

    def test_select_no_results(self):
        rows = self.conn.execute("SELECT * FROM students WHERE grade > 10.0")
        assert rows == []


# ──────────────────────────────────────────────────────────────
# UPDATE
# ──────────────────────────────────────────────────────────────

class TestUpdate:
    @pytest.fixture(autouse=True)
    def seed(self, school_conn):
        self.conn = school_conn
        school_conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
        school_conn.execute("INSERT INTO students VALUES (2, 'Bob', 7.0)")

    def test_update_with_where(self):
        count = self.conn.execute("UPDATE students SET grade = 8.0 WHERE id = 2")
        assert count == 1
        rows = self.conn.execute("SELECT * FROM students WHERE id = 2")
        assert rows[0]['grade'] == 8.0

    def test_update_multiple_columns(self):
        self.conn.execute("UPDATE students SET name = 'Bobby', grade = 7.5 WHERE id = 2")
        rows = self.conn.execute("SELECT * FROM students WHERE id = 2")
        assert rows[0]['name'] == 'Bobby'
        assert rows[0]['grade'] == 7.5

    def test_update_all_rows(self):
        count = self.conn.execute("UPDATE students SET grade = 5.0")
        assert count == 2

    def test_update_unknown_column_raises(self):
        with pytest.raises(ColumnError):
            self.conn.execute("UPDATE students SET ghost = 1 WHERE id = 1")


# ──────────────────────────────────────────────────────────────
# DELETE
# ──────────────────────────────────────────────────────────────

class TestDelete:
    @pytest.fixture(autouse=True)
    def seed(self, school_conn):
        self.conn = school_conn
        school_conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
        school_conn.execute("INSERT INTO students VALUES (2, 'Bob', 7.0)")
        school_conn.execute("INSERT INTO students VALUES (3, 'Carol', 8.5)")

    def test_delete_with_where(self):
        count = self.conn.execute("DELETE FROM students WHERE id = 2")
        assert count == 1
        rows = self.conn.execute("SELECT * FROM students")
        assert len(rows) == 2

    def test_delete_all(self):
        count = self.conn.execute("DELETE FROM students")
        assert count == 3
        rows = self.conn.execute("SELECT * FROM students")
        assert rows == []

    def test_delete_no_match(self):
        count = self.conn.execute("DELETE FROM students WHERE id = 99")
        assert count == 0


# ──────────────────────────────────────────────────────────────
# Data persistence (written to disk and re-read)
# ──────────────────────────────────────────────────────────────

class TestPersistence:
    def test_data_survives_new_connection(self, school_conn):
        school_conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
        school_conn.close()

        conn2 = NanoConnection(data_dir=TEST_DIR)
        conn2.execute("USE school")
        rows = conn2.execute("SELECT * FROM students")
        assert len(rows) == 1
        assert rows[0]['name'] == 'Alice'
