import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from nanopydb import SQLTranslator
from nanopydb.errors import ParseError, UnsupportedQueryError, UnsupportedFeatureError

t = SQLTranslator()


# ──────────────────────────────────────────────────────────────
# SELECT
# ──────────────────────────────────────────────────────────────

class TestSelect:
    def test_select_all_columns(self):
        assert t.translate("SELECT * FROM users") == "select * from users"

    def test_select_named_columns(self):
        assert t.translate("SELECT id, name, email FROM users") == "select id name email from users"

    def test_select_where(self):
        assert t.translate("SELECT * FROM users WHERE id = 1") == "select * from users where id = 1"

    def test_select_order_by_asc(self):
        assert t.translate("SELECT * FROM users ORDER BY name ASC") == "select * from users order by name asc"

    def test_select_order_by_desc(self):
        assert t.translate("SELECT * FROM users ORDER BY age DESC") == "select * from users order by age desc"

    def test_select_order_by_default_asc(self):
        assert t.translate("SELECT * FROM users ORDER BY name") == "select * from users order by name asc"

    def test_select_limit(self):
        assert t.translate("SELECT * FROM users LIMIT 10") == "select * from users limit 10"

    def test_select_full(self):
        sql = "SELECT id, name FROM users WHERE age > 18 ORDER BY name ASC LIMIT 5"
        assert t.translate(sql) == "select id name from users where age > 18 order by name asc limit 5"

    def test_select_distinct(self):
        assert t.translate("SELECT DISTINCT name FROM users") == "select distinct name from users"

    def test_select_strips_semicolon(self):
        assert t.translate("SELECT * FROM users;") == "select * from users"

    def test_select_case_insensitive(self):
        assert t.translate("select * from users") == "select * from users"

    def test_select_group_by_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT id FROM users GROUP BY id")

    def test_select_having_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT id FROM users GROUP BY id HAVING COUNT(id) > 1")

    def test_select_aggregate_count_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT COUNT(id) FROM users")

    def test_select_aggregate_sum_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT SUM(price) FROM orders")

    def test_select_subquery_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users WHERE id IN (SELECT id FROM admins)")

    def test_select_join_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users INNER JOIN orders ON users.id = orders.user_id")

    def test_select_right_join_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users RIGHT JOIN orders ON users.id = orders.user_id")

    def test_select_missing_from_raises(self):
        with pytest.raises(ParseError):
            t.translate("SELECT * WHERE id = 1")

    def test_select_where_in_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users WHERE id IN (1, 2, 3)")

    def test_select_where_like_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users WHERE name LIKE 'A%'")

    def test_select_where_between_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users WHERE age BETWEEN 18 AND 30")

    def test_select_multi_order_by_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM users ORDER BY name ASC, age DESC")


# ──────────────────────────────────────────────────────────────
# INSERT
# ──────────────────────────────────────────────────────────────

class TestInsert:
    def test_insert_with_column_list(self):
        assert t.translate("INSERT INTO users (id, name) VALUES (1, 'Alice')") == \
               "insert into users values 1 'Alice'"

    def test_insert_without_column_list(self):
        assert t.translate("INSERT INTO users VALUES (1, 'Alice', 30)") == \
               "insert into users values 1 'Alice' 30"

    def test_insert_value_with_comma_inside_quotes(self):
        assert t.translate("INSERT INTO users (id, name) VALUES (1, 'Doe, John')") == \
               "insert into users values 1 'Doe, John'"

    def test_insert_malformed_raises(self):
        with pytest.raises(ParseError):
            t.translate("INSERT INTO users SET id = 1")


# ──────────────────────────────────────────────────────────────
# UPDATE
# ──────────────────────────────────────────────────────────────

class TestUpdate:
    def test_update_single_column(self):
        assert t.translate("UPDATE users SET name = 'Bob' WHERE id = 1") == \
               "update users set name = 'Bob' where id = 1"

    def test_update_multiple_columns(self):
        assert t.translate("UPDATE users SET name = 'Bob', age = 25 WHERE id = 1") == \
               "update users set name = 'Bob' age = 25 where id = 1"

    def test_update_without_where(self):
        assert t.translate("UPDATE users SET active = 0") == "update users set active = 0"

    def test_update_missing_set_raises(self):
        with pytest.raises(ParseError):
            t.translate("UPDATE users WHERE id = 1")


# ──────────────────────────────────────────────────────────────
# DELETE
# ──────────────────────────────────────────────────────────────

class TestDelete:
    def test_delete_with_where(self):
        assert t.translate("DELETE FROM users WHERE id = 1") == "delete from users where id = 1"

    def test_delete_without_where(self):
        assert t.translate("DELETE FROM users") == "delete from users"

    def test_delete_malformed_raises(self):
        with pytest.raises(ParseError):
            t.translate("DELETE users WHERE id = 1")


# ──────────────────────────────────────────────────────────────
# CREATE TABLE
# ──────────────────────────────────────────────────────────────

class TestCreateTable:
    def test_basic_create(self):
        assert t.translate("CREATE TABLE users (id INT, name VARCHAR(255))") == \
               "create table users id int4 name varchar"

    def test_create_various_types(self):
        sql = "CREATE TABLE products (id BIGINT, price FLOAT, label CHAR(20), notes TEXT)"
        assert t.translate(sql) == "create table products id int8 price float4 label char20 notes varchar"

    def test_create_primary_key_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("CREATE TABLE users (id INT PRIMARY KEY, name VARCHAR(255))")

    def test_create_not_null_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("CREATE TABLE users (id INT NOT NULL, name VARCHAR(255))")

    def test_create_foreign_key_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("CREATE TABLE orders (id INT, FOREIGN KEY (user_id) REFERENCES users(id))")

    def test_create_unsupported_type_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("CREATE TABLE users (id INT, data JSON)")


# ──────────────────────────────────────────────────────────────
# DROP TABLE / DATABASE
# ──────────────────────────────────────────────────────────────

class TestDrop:
    def test_drop_table(self):
        assert t.translate("DROP TABLE users") == "drop table users"

    def test_drop_table_if_exists(self):
        assert t.translate("DROP TABLE IF EXISTS users") == "drop table users"

    def test_drop_database(self):
        assert t.translate("DROP DATABASE mydb") == "drop database mydb"

    def test_drop_database_if_exists(self):
        assert t.translate("DROP DATABASE IF EXISTS mydb") == "drop database mydb"


# ──────────────────────────────────────────────────────────────
# CREATE DATABASE / USE
# ──────────────────────────────────────────────────────────────

class TestDatabaseOps:
    def test_create_database(self):
        assert t.translate("CREATE DATABASE mydb") == "create database mydb"

    def test_use(self):
        assert t.translate("USE mydb") == "use mydb"


# ──────────────────────────────────────────────────────────────
# Unsupported query types
# ──────────────────────────────────────────────────────────────

class TestUnsupportedQueryTypes:
    def test_explain_raises(self):
        with pytest.raises(UnsupportedQueryError):
            t.translate("EXPLAIN SELECT * FROM users")

    def test_truncate_raises(self):
        with pytest.raises(UnsupportedQueryError):
            t.translate("TRUNCATE TABLE users")

    def test_empty_query_raises(self):
        with pytest.raises(ParseError):
            t.translate("")

    def test_transaction_begin_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("BEGIN")

    def test_union_raises(self):
        with pytest.raises(UnsupportedFeatureError):
            t.translate("SELECT * FROM a UNION SELECT * FROM b")
