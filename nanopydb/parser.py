import re

from .errors import ParseError, UnsupportedQueryError, UnsupportedFeatureError
from .translator import (
    _UNSUPPORTED_CLAUSES,
    _AGGREGATE_FUNCTIONS,
    _UNSUPPORTED_CONSTRAINTS,
    _TYPE_MAP,
)


def _parse_value(val_str: str):
    """Convert a SQL literal string to a Python native value."""
    val_str = val_str.strip()
    if (val_str.startswith("'") and val_str.endswith("'")) or \
       (val_str.startswith('"') and val_str.endswith('"')):
        return val_str[1:-1]
    upper = val_str.upper()
    if upper == 'TRUE':
        return True
    if upper == 'FALSE':
        return False
    if upper == 'NULL':
        return None
    try:
        return int(val_str)
    except ValueError:
        pass
    try:
        return float(val_str)
    except ValueError:
        pass
    return val_str


def _parse_condition(cond: str) -> tuple:
    """Parse 'col op val' into (col, op, python_value)."""
    m = re.match(r'(\w+)\s*(>=|<=|!=|<>|>|<|=)\s*(.+)', cond.strip())
    if not m:
        raise ParseError(f"Cannot parse condition: {cond!r}")
    op = '!=' if m.group(2) == '<>' else m.group(2)
    return (m.group(1), op, _parse_value(m.group(3).strip()))


def _parse_where(where_str: str) -> list:
    """Parse a WHERE clause string into a list of conditions and AND/OR connectors.

    Example:
        "age > 18 AND name = 'Alice'"
        -> [('age', '>', 18), 'AND', ('name', '=', 'Alice')]
    """
    parts = re.split(r'\s+(AND|OR)\s+', where_str.strip(), flags=re.IGNORECASE)
    result = []
    for i, part in enumerate(parts):
        if i % 2 == 0:
            result.append(_parse_condition(part.strip()))
        else:
            result.append(part.upper())
    return result


class SQLParser:
    """Parses standard SQL queries into structured dictionaries for execution."""

    def parse(self, sql: str) -> dict:
        """Parse a SQL string into a structured dict.

        Returns a dict with at minimum a 'type' key indicating the query kind.
        """
        sql = sql.strip().rstrip(';').strip()
        if not sql:
            raise ParseError("Empty query.")

        self._check_globally_unsupported(sql)

        keyword = sql.split()[0].upper()

        if keyword == 'SELECT':
            return self._parse_select(sql)
        elif keyword == 'INSERT':
            return self._parse_insert(sql)
        elif keyword == 'UPDATE':
            return self._parse_update(sql)
        elif keyword == 'DELETE':
            return self._parse_delete(sql)
        elif keyword == 'CREATE':
            second = sql.split()[1].upper() if len(sql.split()) > 1 else ''
            if second == 'TABLE':
                return self._parse_create_table(sql)
            elif second == 'DATABASE':
                return self._parse_create_database(sql)
            raise UnsupportedQueryError(f"CREATE {second} is not supported.")
        elif keyword == 'DROP':
            second = sql.split()[1].upper() if len(sql.split()) > 1 else ''
            if second == 'TABLE':
                return self._parse_drop_table(sql)
            elif second == 'DATABASE':
                return self._parse_drop_database(sql)
            raise UnsupportedQueryError(f"DROP {second} is not supported.")
        elif keyword == 'USE':
            return self._parse_use(sql)
        else:
            raise UnsupportedQueryError(
                f"Query type '{keyword}' is not supported. "
                "Supported: SELECT, INSERT, UPDATE, DELETE, CREATE TABLE, DROP TABLE, "
                "CREATE DATABASE, DROP DATABASE, USE."
            )

    # ------------------------------------------------------------------
    # Global checks (same rules as SQLTranslator)
    # ------------------------------------------------------------------

    def _check_globally_unsupported(self, sql: str) -> None:
        upper = sql.upper()
        for pattern, message in _UNSUPPORTED_CLAUSES:
            if re.search(pattern, upper):
                raise UnsupportedFeatureError(message)
        for func in _AGGREGATE_FUNCTIONS:
            if func in upper:
                raise UnsupportedFeatureError(
                    f"Aggregate function {func.rstrip('(')}() is not supported."
                )
        if re.search(r'\(\s*SELECT\b', upper):
            raise UnsupportedFeatureError("Subqueries are not supported.")

    def _check_where(self, where: str) -> None:
        upper = where.upper()
        if re.search(r'\bIN\s*\(', upper):
            raise UnsupportedFeatureError("IN (...) in WHERE is not supported.")
        if re.search(r'\bBETWEEN\b', upper):
            raise UnsupportedFeatureError("BETWEEN in WHERE is not supported.")
        if re.search(r'\bLIKE\b', upper):
            raise UnsupportedFeatureError("LIKE in WHERE is not supported.")
        if re.search(r'\bIS\s+(NOT\s+)?NULL\b', upper):
            raise UnsupportedFeatureError("IS NULL / IS NOT NULL is not supported.")

    # ------------------------------------------------------------------
    # Statement parsers
    # ------------------------------------------------------------------

    def _parse_select(self, sql: str) -> dict:
        upper = sql.upper()

        if re.search(r'\b(RIGHT|FULL|CROSS)\s+JOIN\b', upper):
            raise UnsupportedFeatureError("RIGHT/FULL/CROSS JOIN is not supported.")
        if re.search(r'\b(INNER|LEFT)\s+JOIN\b', upper):
            raise UnsupportedFeatureError("JOIN is not supported.")

        remaining = sql

        limit = None
        m = re.search(r'(?i)\s+LIMIT\s+(\d+)\s*$', remaining)
        if m:
            limit = int(m.group(1))
            remaining = remaining[:m.start()]

        order_by = None
        m = re.search(r'(?i)\s+ORDER\s+BY\s+(\w+)(?:\s+(ASC|DESC))?\s*$', remaining)
        if m:
            order_by = (m.group(1), (m.group(2) or 'ASC').upper())
            remaining = remaining[:m.start()]
        elif re.search(r'(?i)\bORDER\s+BY\b', remaining):
            raise UnsupportedFeatureError("Only single-column ORDER BY is supported.")

        where = None
        m = re.search(r'(?i)\s+WHERE\s+(.+)$', remaining)
        if m:
            where_str = m.group(1).strip()
            self._check_where(where_str)
            where = _parse_where(where_str)
            remaining = remaining[:m.start()]

        m = re.search(r'(?i)\s+FROM\s+(\S+)\s*$', remaining)
        if not m:
            raise ParseError("SELECT is missing a FROM clause.")
        table = m.group(1)
        remaining = remaining[:m.start()]

        m = re.match(r'(?i)^\s*SELECT\s+(?:(DISTINCT)\s+)?(.+)$', remaining.strip())
        if not m:
            raise ParseError("Could not parse SELECT columns.")

        distinct = bool(m.group(1))
        cols_str = m.group(2).strip()
        columns = ['*'] if cols_str == '*' else [c.strip() for c in re.split(r'\s*,\s*', cols_str)]

        return {
            'type': 'SELECT',
            'table': table,
            'columns': columns,
            'distinct': distinct,
            'where': where,
            'order_by': order_by,
            'limit': limit,
        }

    def _parse_insert(self, sql: str) -> dict:
        # INSERT INTO t (col1, col2) VALUES (v1, v2)
        m = re.match(
            r'(?i)INSERT\s+INTO\s+(\S+)\s*\(([^)]+)\)\s*VALUES\s*\(([^)]*)\)',
            sql,
        )
        if m:
            col_names = [c.strip() for c in m.group(2).split(',')]
            values = [_parse_value(v) for v in self._split_values(m.group(3))]
            if len(col_names) != len(values):
                raise ParseError("Number of columns and values do not match.")
            return {'type': 'INSERT', 'table': m.group(1), 'columns': col_names, 'values': values}

        # INSERT INTO t VALUES (v1, v2)
        m = re.match(
            r'(?i)INSERT\s+INTO\s+(\S+)\s+VALUES\s*\(([^)]*)\)',
            sql,
        )
        if m:
            values = [_parse_value(v) for v in self._split_values(m.group(2))]
            return {'type': 'INSERT', 'table': m.group(1), 'columns': None, 'values': values}

        raise ParseError(f"Could not parse INSERT statement: {sql!r}")

    def _parse_update(self, sql: str) -> dict:
        where = None
        m = re.search(r'(?i)\s+WHERE\s+(.+)$', sql)
        if m:
            where_str = m.group(1).strip()
            self._check_where(where_str)
            where = _parse_where(where_str)
            sql = sql[:m.start()]

        m_table = re.match(r'(?i)UPDATE\s+(\S+)', sql)
        m_set = re.search(r'(?i)\bSET\b\s+(.+)$', sql)
        if not m_table or not m_set:
            raise ParseError(f"Could not parse UPDATE statement: {sql!r}")

        assignments = []
        for part in re.split(r'\s*,\s*', m_set.group(1).strip()):
            am = re.match(r'(\w+)\s*=\s*(.+)', part.strip())
            if not am:
                raise ParseError(f"Invalid SET assignment: {part!r}")
            assignments.append((am.group(1), _parse_value(am.group(2).strip())))

        return {'type': 'UPDATE', 'table': m_table.group(1), 'assignments': assignments, 'where': where}

    def _parse_delete(self, sql: str) -> dict:
        m = re.match(r'(?i)DELETE\s+FROM\s+(\S+)(?:\s+WHERE\s+(.+))?$', sql)
        if not m:
            raise ParseError(f"Could not parse DELETE statement: {sql!r}")

        where = None
        if m.group(2):
            where_str = m.group(2).strip()
            self._check_where(where_str)
            where = _parse_where(where_str)

        return {'type': 'DELETE', 'table': m.group(1), 'where': where}

    def _parse_create_table(self, sql: str) -> dict:
        m = re.match(r'(?i)CREATE\s+TABLE\s+(\S+)\s*\((.+)\)\s*$', sql, re.DOTALL)
        if not m:
            raise ParseError(f"Could not parse CREATE TABLE: {sql!r}")

        upper_cols = m.group(2).upper()
        for constraint in _UNSUPPORTED_CONSTRAINTS:
            if re.search(r'\b' + constraint.replace(' ', r'\s+') + r'\b', upper_cols):
                raise UnsupportedFeatureError(
                    f"Constraint '{constraint}' is not supported. "
                    "Only basic column name + type definitions are allowed."
                )

        columns = []
        for col_def in self._split_column_defs(m.group(2)):
            parts = col_def.strip().split()
            if len(parts) < 2:
                raise ParseError(f"Invalid column definition: {col_def!r}")
            columns.append({'name': parts[0], 'type': self._map_type(parts[1].upper())})

        return {'type': 'CREATE_TABLE', 'table': m.group(1), 'columns': columns}

    def _parse_drop_table(self, sql: str) -> dict:
        m = re.match(r'(?i)DROP\s+TABLE\s+(IF\s+EXISTS\s+)?(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse DROP TABLE: {sql!r}")
        return {'type': 'DROP_TABLE', 'table': m.group(2), 'if_exists': bool(m.group(1))}

    def _parse_create_database(self, sql: str) -> dict:
        m = re.match(r'(?i)CREATE\s+DATABASE\s+(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse CREATE DATABASE: {sql!r}")
        return {'type': 'CREATE_DATABASE', 'name': m.group(1)}

    def _parse_drop_database(self, sql: str) -> dict:
        m = re.match(r'(?i)DROP\s+DATABASE\s+(IF\s+EXISTS\s+)?(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse DROP DATABASE: {sql!r}")
        return {'type': 'DROP_DATABASE', 'name': m.group(2), 'if_exists': bool(m.group(1))}

    def _parse_use(self, sql: str) -> dict:
        m = re.match(r'(?i)USE\s+(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse USE: {sql!r}")
        return {'type': 'USE', 'name': m.group(1)}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _map_type(self, sql_type: str) -> str:
        base_match = re.match(r'([A-Z]+)', sql_type)
        if not base_match:
            raise ParseError(f"Could not determine base type from: {sql_type!r}")
        base = base_match.group(1).lower()

        if base == 'char':
            size_match = re.match(r'CHAR\((\d+)\)', sql_type)
            if size_match:
                return f'char{size_match.group(1)}'

        if base not in _TYPE_MAP:
            raise UnsupportedFeatureError(
                f"SQL type '{sql_type}' is not supported. "
                f"Supported: {', '.join(_TYPE_MAP)}."
            )
        return _TYPE_MAP[base]

    def _split_values(self, values_str: str) -> list:
        values, current, in_quote, quote_char = [], '', False, None
        for ch in values_str:
            if ch in ("'", '"') and not in_quote:
                in_quote, quote_char = True, ch
                current += ch
            elif ch == quote_char and in_quote:
                in_quote, quote_char = False, None
                current += ch
            elif ch == ',' and not in_quote:
                values.append(current.strip())
                current = ''
            else:
                current += ch
        if current.strip():
            values.append(current.strip())
        return values

    def _split_column_defs(self, cols_str: str) -> list:
        defs, current, depth = [], '', 0
        for ch in cols_str:
            if ch == '(':
                depth += 1
                current += ch
            elif ch == ')':
                depth -= 1
                current += ch
            elif ch == ',' and depth == 0:
                defs.append(current.strip())
                current = ''
            else:
                current += ch
        if current.strip():
            defs.append(current.strip())
        return defs
