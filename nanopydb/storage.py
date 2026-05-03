import json
import os
import shutil

from .errors import (
    NanoPyDBError,
    NoDatabaseSelectedError,
    DatabaseNotFoundError,
    DatabaseAlreadyExistsError,
    TableNotFoundError,
    TableAlreadyExistsError,
    ColumnError,
)

_SCHEMA_FILE = '_schema.json'


def _coerce(value, nano_type: str):
    """Cast a Python value to the type expected by the column."""
    if value is None:
        return None
    if nano_type.startswith('int') or nano_type.startswith('uint'):
        return int(value)
    if nano_type.startswith('float'):
        return float(value)
    if nano_type.startswith('char') or nano_type == 'varchar':
        return str(value)
    return value


def _evaluate_conditions(row: dict, conditions: list) -> bool:
    """Evaluate a parsed WHERE condition list against a row dict.

    conditions alternates between condition tuples and 'AND'/'OR' strings:
        [('age', '>', 18), 'AND', ('name', '=', 'Alice')]
    """
    if not conditions:
        return True

    result = _eval_one(row, conditions[0])
    i = 1
    while i < len(conditions):
        connector = conditions[i]
        next_result = _eval_one(row, conditions[i + 1])
        result = (result and next_result) if connector == 'AND' else (result or next_result)
        i += 2
    return result


def _eval_one(row: dict, condition: tuple) -> bool:
    col, op, val = condition
    if col not in row:
        return False

    row_val = row[col]

    # Coerce types so e.g. stored int can be compared to string literal and vice versa
    if isinstance(val, (int, float)) and isinstance(row_val, str):
        try:
            row_val = type(val)(row_val)
        except (ValueError, TypeError):
            pass
    elif isinstance(val, str) and isinstance(row_val, (int, float)):
        try:
            val = type(row_val)(val)
        except (ValueError, TypeError):
            pass

    try:
        if op == '=':  return row_val == val
        if op == '!=': return row_val != val
        if op == '>':  return row_val > val
        if op == '<':  return row_val < val
        if op == '>=': return row_val >= val
        if op == '<=': return row_val <= val
    except TypeError:
        return False
    return False


class Storage:
    """File-based storage backend for NanoPyDB.

    Directory layout::

        <data_dir>/
        ├── mydb/
        │   ├── _schema.json       ← column names and types for every table
        │   ├── users.json         ← rows as a JSON array
        │   └── orders.json
        └── otherdb/
            └── ...
    """

    def __init__(self, data_dir: str):
        self._data_dir = os.path.abspath(data_dir)
        self._current_db: str | None = None
        os.makedirs(self._data_dir, exist_ok=True)

    @property
    def current_database(self) -> str | None:
        return self._current_db

    # ------------------------------------------------------------------
    # Database operations
    # ------------------------------------------------------------------

    def create_database(self, name: str) -> None:
        path = self._db_path(name)
        if os.path.exists(path):
            raise DatabaseAlreadyExistsError(f"Database '{name}' already exists.")
        os.makedirs(path)
        self._write_schema(name, {})

    def drop_database(self, name: str, if_exists: bool = False) -> None:
        path = self._db_path(name)
        if not os.path.exists(path):
            if if_exists:
                return
            raise DatabaseNotFoundError(f"Database '{name}' does not exist.")
        shutil.rmtree(path)
        if self._current_db == name:
            self._current_db = None

    def use_database(self, name: str) -> None:
        if not os.path.exists(self._db_path(name)):
            raise DatabaseNotFoundError(f"Database '{name}' does not exist.")
        self._current_db = name

    # ------------------------------------------------------------------
    # Table operations
    # ------------------------------------------------------------------

    def create_table(self, name: str, columns: list) -> None:
        """Create a table.

        Args:
            name: Table name.
            columns: List of ``{'name': str, 'type': str}`` dicts.
        """
        self._require_db()
        schema = self._read_schema()
        if name in schema:
            raise TableAlreadyExistsError(f"Table '{name}' already exists.")
        schema[name] = {
            'columns': [c['name'] for c in columns],
            'types':   {c['name']: c['type'] for c in columns},
        }
        self._write_schema(self._current_db, schema)
        self._write_table(name, [])

    def drop_table(self, name: str, if_exists: bool = False) -> None:
        self._require_db()
        schema = self._read_schema()
        if name not in schema:
            if if_exists:
                return
            raise TableNotFoundError(f"Table '{name}' does not exist.")
        del schema[name]
        self._write_schema(self._current_db, schema)
        path = self._table_path(name)
        if os.path.exists(path):
            os.remove(path)

    # ------------------------------------------------------------------
    # DML
    # ------------------------------------------------------------------

    def insert(self, table: str, columns, values: list) -> dict:
        """Insert one row and return it.

        Args:
            table: Table name.
            columns: Ordered list of column names, or ``None`` for positional insert.
            values: Python values in the same order as *columns*.
        """
        self._require_db()
        tschema = self._get_table_schema(table)
        col_names = tschema['columns']
        col_types = tschema['types']

        if columns is None:
            if len(values) != len(col_names):
                raise ColumnError(
                    f"Table '{table}' has {len(col_names)} columns "
                    f"but {len(values)} value(s) were given."
                )
            row = {col: _coerce(val, col_types[col]) for col, val in zip(col_names, values)}
        else:
            unknown = [c for c in columns if c not in col_names]
            if unknown:
                raise ColumnError(f"Unknown column(s) in INSERT: {', '.join(unknown)}")
            row = {col: _coerce(val, col_types[col]) for col, val in zip(columns, values)}

        rows = self._read_table(table)
        rows.append(row)
        self._write_table(table, rows)
        return row

    def select(self, table: str, columns: list, where=None,
               order_by=None, limit=None, distinct=False) -> list:
        """Return matching rows as a list of dicts."""
        self._require_db()
        self._get_table_schema(table)
        rows = self._read_table(table)

        if where:
            rows = [r for r in rows if _evaluate_conditions(r, where)]

        if columns != ['*']:
            rows = [{col: r.get(col) for col in columns} for r in rows]

        if distinct:
            seen, unique = set(), []
            for r in rows:
                key = tuple(sorted(r.items()))
                if key not in seen:
                    seen.add(key)
                    unique.append(r)
            rows = unique

        if order_by:
            col, direction = order_by
            rows = sorted(
                rows,
                key=lambda r: (r.get(col) is None, r.get(col)),
                reverse=(direction == 'DESC'),
            )

        if limit is not None:
            rows = rows[:limit]

        return rows

    def update(self, table: str, assignments: list, where=None) -> int:
        """Update matching rows. Returns number of rows changed."""
        self._require_db()
        tschema = self._get_table_schema(table)
        col_types = tschema['types']
        rows = self._read_table(table)

        count = 0
        for row in rows:
            if where is None or _evaluate_conditions(row, where):
                for col, val in assignments:
                    if col not in col_types:
                        raise ColumnError(f"Unknown column '{col}' in table '{table}'.")
                    row[col] = _coerce(val, col_types[col])
                count += 1

        self._write_table(table, rows)
        return count

    def delete(self, table: str, where=None) -> int:
        """Delete matching rows. Returns number of rows removed."""
        self._require_db()
        self._get_table_schema(table)
        rows = self._read_table(table)

        if where is None:
            self._write_table(table, [])
            return len(rows)

        kept = [r for r in rows if not _evaluate_conditions(r, where)]
        self._write_table(table, kept)
        return len(rows) - len(kept)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _require_db(self) -> None:
        if not self._current_db:
            raise NoDatabaseSelectedError(
                "No database selected. Run: USE <database>"
            )

    def _db_path(self, name: str) -> str:
        return os.path.join(self._data_dir, name)

    def _table_path(self, name: str) -> str:
        return os.path.join(self._data_dir, self._current_db, f'{name}.json')

    def _schema_path(self, db_name: str) -> str:
        return os.path.join(self._data_dir, db_name, _SCHEMA_FILE)

    def _read_schema(self) -> dict:
        with open(self._schema_path(self._current_db)) as f:
            return json.load(f)

    def _write_schema(self, db_name: str, schema: dict) -> None:
        with open(self._schema_path(db_name), 'w') as f:
            json.dump(schema, f, indent=2)

    def _get_table_schema(self, table: str) -> dict:
        schema = self._read_schema()
        if table not in schema:
            raise TableNotFoundError(
                f"Table '{table}' does not exist in database '{self._current_db}'."
            )
        return schema[table]

    def _read_table(self, name: str) -> list:
        path = self._table_path(name)
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return json.load(f)

    def _write_table(self, name: str, rows: list) -> None:
        with open(self._table_path(name), 'w') as f:
            json.dump(rows, f, indent=2)
