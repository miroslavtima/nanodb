import re

from .errors import ParseError, UnsupportedQueryError, UnsupportedFeatureError

# Standard SQL type -> NanoDB type
_TYPE_MAP = {
    'tinyint':  'int1',
    'smallint': 'int2',
    'int':      'int4',
    'integer':  'int4',
    'bigint':   'int8',
    'float':    'float4',
    'real':     'float4',
    'double':   'float8',
    'boolean':  'uint1',
    'bool':     'uint1',
    'varchar':  'varchar',
    'text':     'varchar',
    'char':     'char',
}

# SQL features with no equivalent in NanoDB
_UNSUPPORTED_CLAUSES = [
    (r'\bGROUP\s+BY\b',   'GROUP BY is not supported in NanoDB'),
    (r'\bHAVING\b',        'HAVING is not supported in NanoDB'),
    (r'\bUNION\b',         'UNION is not supported in NanoDB'),
    (r'\bINTERSECT\b',     'INTERSECT is not supported in NanoDB'),
    (r'\bEXCEPT\b',        'EXCEPT is not supported in NanoDB'),
    (r'\bBEGIN\b',         'Transactions (BEGIN) are not supported in NanoDB'),
    (r'\bCOMMIT\b',        'Transactions (COMMIT) are not supported in NanoDB'),
    (r'\bROLLBACK\b',      'Transactions (ROLLBACK) are not supported in NanoDB'),
]

_AGGREGATE_FUNCTIONS = ['COUNT(', 'SUM(', 'AVG(', 'MAX(', 'MIN(']

_UNSUPPORTED_CONSTRAINTS = [
    'PRIMARY KEY',
    'FOREIGN KEY',
    'NOT NULL',
    'DEFAULT',
    'CHECK',
    'UNIQUE',
    'AUTO_INCREMENT',
    'AUTOINCREMENT',
]


class SQLTranslator:
    """Translates basic standard SQL queries into NanoDB query syntax."""

    def translate(self, sql: str) -> str:
        """Translate a SQL query string to its NanoDB equivalent.

        Args:
            sql: A standard SQL query (SELECT, INSERT, UPDATE, DELETE,
                 CREATE TABLE, DROP TABLE, CREATE DATABASE, DROP DATABASE, USE).

        Returns:
            The query string in NanoDB syntax.

        Raises:
            ParseError: Query structure cannot be parsed.
            UnsupportedQueryError: Query type is not supported.
            UnsupportedFeatureError: Query uses a feature NanoDB does not support.
        """
        sql = sql.strip().rstrip(';').strip()
        if not sql:
            raise ParseError("Empty query.")

        self._check_globally_unsupported(sql)

        keyword = sql.split()[0].upper()

        if keyword == 'SELECT':
            return self._translate_select(sql)
        elif keyword == 'INSERT':
            return self._translate_insert(sql)
        elif keyword == 'UPDATE':
            return self._translate_update(sql)
        elif keyword == 'DELETE':
            return self._translate_delete(sql)
        elif keyword == 'CREATE':
            second = sql.split()[1].upper() if len(sql.split()) > 1 else ''
            if second == 'TABLE':
                return self._translate_create_table(sql)
            elif second == 'DATABASE':
                return self._translate_create_database(sql)
            raise UnsupportedQueryError(
                f"CREATE {second} is not supported. Supported: CREATE TABLE, CREATE DATABASE."
            )
        elif keyword == 'DROP':
            second = sql.split()[1].upper() if len(sql.split()) > 1 else ''
            if second == 'TABLE':
                return self._translate_drop_table(sql)
            elif second == 'DATABASE':
                return self._translate_drop_database(sql)
            raise UnsupportedQueryError(
                f"DROP {second} is not supported. Supported: DROP TABLE, DROP DATABASE."
            )
        elif keyword == 'USE':
            return self._translate_use(sql)
        else:
            raise UnsupportedQueryError(
                f"Query type '{keyword}' is not supported. "
                "Supported types: SELECT, INSERT, UPDATE, DELETE, "
                "CREATE TABLE, DROP TABLE, CREATE DATABASE, DROP DATABASE, USE."
            )

    # ------------------------------------------------------------------
    # Global checks
    # ------------------------------------------------------------------

    def _check_globally_unsupported(self, sql: str) -> None:
        upper = sql.upper()

        for pattern, message in _UNSUPPORTED_CLAUSES:
            if re.search(pattern, upper):
                raise UnsupportedFeatureError(message)

        for func in _AGGREGATE_FUNCTIONS:
            if func in upper:
                raise UnsupportedFeatureError(
                    f"Aggregate function {func.rstrip('(')}() is not supported in NanoDB."
                )

        if re.search(r'\(\s*SELECT\b', upper):
            raise UnsupportedFeatureError("Subqueries are not supported in NanoDB.")

    # ------------------------------------------------------------------
    # SELECT
    # ------------------------------------------------------------------

    def _translate_select(self, sql: str) -> str:
        upper = sql.upper()

        if re.search(r'\b(RIGHT|FULL|CROSS)\s+JOIN\b', upper):
            raise UnsupportedFeatureError(
                "RIGHT JOIN, FULL JOIN, and CROSS JOIN are not supported in NanoDB."
            )
        if re.search(r'\b(INNER|LEFT)\s+JOIN\b', upper):
            raise UnsupportedFeatureError(
                "JOIN support in NanoDB is incomplete and not supported by this translator."
            )

        remaining = sql

        # Strip LIMIT from the end
        limit_part = ''
        m = re.search(r'(?i)\s+LIMIT\s+(\d+)\s*$', remaining)
        if m:
            limit_part = f' limit {m.group(1)}'
            remaining = remaining[:m.start()]

        # Strip ORDER BY from the end (single column only)
        order_part = ''
        m = re.search(r'(?i)\s+ORDER\s+BY\s+(\w+)(?:\s+(ASC|DESC))?\s*$', remaining)
        if m:
            direction = (m.group(2) or 'ASC').lower()
            order_part = f' order by {m.group(1)} {direction}'
            remaining = remaining[:m.start()]
        elif re.search(r'(?i)\bORDER\s+BY\b', remaining):
            raise UnsupportedFeatureError(
                "Only single-column ORDER BY is supported in NanoDB."
            )

        # Strip WHERE
        where_part = ''
        m = re.search(r'(?i)\s+WHERE\s+(.+)$', remaining)
        if m:
            where_clause = m.group(1).strip()
            self._check_where_clause(where_clause)
            where_part = f' where {where_clause}'
            remaining = remaining[:m.start()]

        # Extract FROM <table>
        m = re.search(r'(?i)\s+FROM\s+(\S+)\s*$', remaining)
        if not m:
            raise ParseError("SELECT is missing a FROM clause.")
        table = m.group(1)
        remaining = remaining[:m.start()]

        # Parse SELECT [DISTINCT] <columns>
        m = re.match(r'(?i)^\s*SELECT\s+(?:(DISTINCT)\s+)?(.+)$', remaining.strip())
        if not m:
            raise ParseError("Could not parse SELECT columns.")

        distinct_part = 'distinct ' if m.group(1) else ''
        cols_str = m.group(2).strip()
        cols = '*' if cols_str == '*' else re.sub(r'\s*,\s*', ' ', cols_str)

        return f'select {distinct_part}{cols} from {table}{where_part}{order_part}{limit_part}'

    def _check_where_clause(self, where: str) -> None:
        upper = where.upper()
        if re.search(r'\bIN\s*\(', upper):
            raise UnsupportedFeatureError("IN (...) in WHERE is not supported in NanoDB.")
        if re.search(r'\bBETWEEN\b', upper):
            raise UnsupportedFeatureError("BETWEEN in WHERE is not supported in NanoDB.")
        if re.search(r'\bLIKE\b', upper):
            raise UnsupportedFeatureError("LIKE in WHERE is not supported in NanoDB.")
        if re.search(r'\bIS\s+(NOT\s+)?NULL\b', upper):
            raise UnsupportedFeatureError("IS NULL / IS NOT NULL is not supported in NanoDB.")

    # ------------------------------------------------------------------
    # INSERT
    # ------------------------------------------------------------------

    def _translate_insert(self, sql: str) -> str:
        # INSERT INTO table (col1, col2) VALUES (v1, v2)
        m = re.match(
            r'(?i)INSERT\s+INTO\s+(\S+)\s*\([^)]+\)\s*VALUES\s*\(([^)]*)\)',
            sql,
        )
        if m:
            values = self._split_values(m.group(2))
            return f"insert into {m.group(1)} values {' '.join(values)}"

        # INSERT INTO table VALUES (v1, v2)
        m = re.match(
            r'(?i)INSERT\s+INTO\s+(\S+)\s+VALUES\s*\(([^)]*)\)',
            sql,
        )
        if m:
            values = self._split_values(m.group(2))
            return f"insert into {m.group(1)} values {' '.join(values)}"

        raise ParseError(f"Could not parse INSERT statement: {sql!r}")

    # ------------------------------------------------------------------
    # UPDATE
    # ------------------------------------------------------------------

    def _translate_update(self, sql: str) -> str:
        # Extract WHERE
        where_part = ''
        m = re.search(r'(?i)\s+WHERE\s+(.+)$', sql)
        if m:
            where_clause = m.group(1).strip()
            self._check_where_clause(where_clause)
            where_part = f' where {where_clause}'
            sql = sql[:m.start()]

        m_table = re.match(r'(?i)UPDATE\s+(\S+)', sql)
        m_set = re.search(r'(?i)\bSET\b\s+(.+)$', sql)

        if not m_table or not m_set:
            raise ParseError(f"Could not parse UPDATE statement: {sql!r}")

        table = m_table.group(1)
        # Remove commas between assignments: col1 = v1, col2 = v2 -> col1 = v1 col2 = v2
        assignments = re.split(r'\s*,\s*', m_set.group(1).strip())
        set_nano = ' '.join(a.strip() for a in assignments)

        return f'update {table} set {set_nano}{where_part}'

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    def _translate_delete(self, sql: str) -> str:
        m = re.match(r'(?i)DELETE\s+FROM\s+(\S+)(?:\s+WHERE\s+(.+))?$', sql)
        if not m:
            raise ParseError(f"Could not parse DELETE statement: {sql!r}")

        table = m.group(1)
        if m.group(2):
            self._check_where_clause(m.group(2).strip())
            return f'delete from {table} where {m.group(2).strip()}'
        return f'delete from {table}'

    # ------------------------------------------------------------------
    # CREATE TABLE
    # ------------------------------------------------------------------

    def _translate_create_table(self, sql: str) -> str:
        m = re.match(r'(?i)CREATE\s+TABLE\s+(\S+)\s*\((.+)\)\s*$', sql, re.DOTALL)
        if not m:
            raise ParseError(f"Could not parse CREATE TABLE statement: {sql!r}")

        table = m.group(1)
        cols_str = m.group(2)

        upper_cols = cols_str.upper()
        for constraint in _UNSUPPORTED_CONSTRAINTS:
            if re.search(r'\b' + constraint.replace(' ', r'\s+') + r'\b', upper_cols):
                raise UnsupportedFeatureError(
                    f"Constraint '{constraint}' is not supported in NanoDB. "
                    "Only basic column name + type definitions are allowed."
                )

        col_defs = self._split_column_defs(cols_str)
        nano_cols = []
        for col_def in col_defs:
            col_def = col_def.strip()
            if not col_def:
                continue
            parts = col_def.split()
            if len(parts) < 2:
                raise ParseError(f"Invalid column definition: {col_def!r}")
            col_name = parts[0]
            nano_type = self._map_sql_type(parts[1].upper())
            nano_cols.append(f'{col_name} {nano_type}')

        return f"create table {table} {' '.join(nano_cols)}"

    # ------------------------------------------------------------------
    # DROP TABLE / DATABASE
    # ------------------------------------------------------------------

    def _translate_drop_table(self, sql: str) -> str:
        m = re.match(r'(?i)DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse DROP TABLE statement: {sql!r}")
        return f'drop table {m.group(1)}'

    def _translate_create_database(self, sql: str) -> str:
        m = re.match(r'(?i)CREATE\s+DATABASE\s+(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse CREATE DATABASE statement: {sql!r}")
        return f'create database {m.group(1)}'

    def _translate_drop_database(self, sql: str) -> str:
        m = re.match(r'(?i)DROP\s+DATABASE\s+(?:IF\s+EXISTS\s+)?(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse DROP DATABASE statement: {sql!r}")
        return f'drop database {m.group(1)}'

    def _translate_use(self, sql: str) -> str:
        m = re.match(r'(?i)USE\s+(\S+)', sql)
        if not m:
            raise ParseError(f"Could not parse USE statement: {sql!r}")
        return f'use {m.group(1)}'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _map_sql_type(self, sql_type: str) -> str:
        """Map a SQL type string (e.g. 'VARCHAR(255)') to a NanoDB type (e.g. 'varchar')."""
        base_match = re.match(r'([A-Z]+)', sql_type)
        if not base_match:
            raise ParseError(f"Could not determine base type from: {sql_type!r}")
        base = base_match.group(1).lower()

        # CHAR(n) -> charN
        if base == 'char':
            size_match = re.match(r'CHAR\((\d+)\)', sql_type)
            if size_match:
                return f'char{size_match.group(1)}'

        if base not in _TYPE_MAP:
            raise UnsupportedFeatureError(
                f"SQL type '{sql_type}' is not supported in NanoDB. "
                f"Supported types: {', '.join(_TYPE_MAP)}."
            )
        return _TYPE_MAP[base]

    def _split_values(self, values_str: str) -> list:
        """Split comma-separated VALUES, respecting quoted strings."""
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
        """Split column definitions by comma, respecting nested parentheses."""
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
