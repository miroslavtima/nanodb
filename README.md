# NanoPyDB

A lightweight, file-based Python database library that accepts standard SQL queries.
Data is stored as JSON files on disk — no server, no external dependencies.

## How it works

```
SQL query  →  SQLParser  →  structured dict  →  Storage (JSON files)
```

The `SQLTranslator` class can also convert SQL to NanoDB syntax strings independently.

---

## Requirements

- Python 3.10+

---

## Setup

Create and activate a project-local virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate      # macOS / Linux
.venv\Scripts\activate         # Windows
```

Install dependencies (only `pytest` for testing):

```bash
pip install pytest
```

---

## Run the sample

The sample creates a `school` database with `students`, `courses`, and `enrollments` tables,
inserts data, and runs several queries.

```bash
python sample.py
```

Data is saved to `./sample_data/`. Re-running the script will reuse the existing database.

---

## Run the tests

```bash
python -m pytest tests/ -v
```

There are two test files:

| File | What it covers |
|---|---|
| `tests/test_translator.py` | SQL → NanoDB syntax translation, unsupported feature errors |
| `tests/test_connection.py` | Full end-to-end: insert, select, update, delete, persistence |

---

## Usage

```python
from nanopydb import NanoConnection

conn = NanoConnection(data_dir='./mydata')

conn.execute("CREATE DATABASE school")
conn.execute("USE school")
conn.execute("CREATE TABLE students (id INT, name VARCHAR(255), grade FLOAT)")

conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
conn.execute("INSERT INTO students (id, name, grade) VALUES (2, 'Bob', 7.0)")

rows = conn.execute("SELECT * FROM students WHERE grade > 8.0 ORDER BY grade DESC")
for row in rows:
    print(row)

conn.execute("UPDATE students SET grade = 8.0 WHERE id = 2")
conn.execute("DELETE FROM students WHERE id = 1")
```

### Supported SQL

| Statement | Example |
|---|---|
| `CREATE DATABASE` | `CREATE DATABASE mydb` |
| `DROP DATABASE` | `DROP DATABASE IF EXISTS mydb` |
| `USE` | `USE mydb` |
| `CREATE TABLE` | `CREATE TABLE t (id INT, name VARCHAR(255))` |
| `DROP TABLE` | `DROP TABLE IF EXISTS t` |
| `INSERT` | `INSERT INTO t VALUES (1, 'x')` |
| `INSERT` (named) | `INSERT INTO t (id, name) VALUES (1, 'x')` |
| `SELECT` | `SELECT * FROM t WHERE age > 18 ORDER BY name ASC LIMIT 10` |
| `SELECT DISTINCT` | `SELECT DISTINCT name FROM t` |
| `UPDATE` | `UPDATE t SET name = 'y', age = 20 WHERE id = 1` |
| `DELETE` | `DELETE FROM t WHERE id = 1` |

### Supported column types

| SQL type | Stored as |
|---|---|
| `TINYINT` | 1-byte int |
| `SMALLINT` | 2-byte int |
| `INT`, `INTEGER` | 4-byte int |
| `BIGINT` | 8-byte int |
| `FLOAT`, `REAL` | 4-byte float |
| `DOUBLE` | 8-byte float |
| `VARCHAR(n)`, `TEXT` | string |
| `CHAR(n)` | fixed-length string |
| `BOOLEAN`, `BOOL` | 0 / 1 |

### Unsupported features

The following will raise `UnsupportedFeatureError` or `UnsupportedQueryError`:

- `GROUP BY`, `HAVING`
- Aggregate functions: `COUNT()`, `SUM()`, `AVG()`, `MAX()`, `MIN()`
- `JOIN` (any kind)
- Subqueries
- `UNION`, `INTERSECT`, `EXCEPT`
- `WHERE ... IN (...)`, `BETWEEN`, `LIKE`, `IS NULL`
- Multi-column `ORDER BY`
- Constraints: `PRIMARY KEY`, `FOREIGN KEY`, `NOT NULL`, `DEFAULT`, `UNIQUE`, `AUTO_INCREMENT`
- Transactions: `BEGIN`, `COMMIT`, `ROLLBACK`

---

## Error reference

| Exception | When raised |
|---|---|
| `ParseError` | Query structure cannot be parsed |
| `UnsupportedQueryError` | Query type is not supported (e.g. `EXPLAIN`) |
| `UnsupportedFeatureError` | Query uses a feature NanoDB cannot handle |
| `NoDatabaseSelectedError` | No `USE <db>` was called before a table operation |
| `DatabaseNotFoundError` | Target database does not exist |
| `DatabaseAlreadyExistsError` | Database already exists on `CREATE DATABASE` |
| `TableNotFoundError` | Target table does not exist |
| `TableAlreadyExistsError` | Table already exists on `CREATE TABLE` |
| `ColumnError` | Wrong number of columns or unknown column name |

```python
from nanopydb.errors import UnsupportedFeatureError, TableNotFoundError

try:
    conn.execute("SELECT COUNT(id) FROM students")
except UnsupportedFeatureError as e:
    print(f"Not supported: {e}")
```

---

## Project structure

```
nanopydb/
├── nanopydb/
│   ├── __init__.py       # package exports
│   ├── errors.py         # all exception classes
│   ├── translator.py     # SQL → NanoDB syntax string (SQLTranslator)
│   ├── parser.py         # SQL → structured dict (SQLParser)
│   ├── storage.py        # JSON file storage backend
│   └── connection.py     # NanoConnection — main entry point
├── tests/
│   ├── test_translator.py
│   └── test_connection.py
├── sample.py             # runnable example with sample data
└── README.md
```
