class NanoPyDBError(Exception):
    """Base exception for all NanoPyDB errors."""
    pass


class ParseError(NanoPyDBError):
    """Raised when a SQL query cannot be parsed."""
    pass


class UnsupportedQueryError(NanoPyDBError):
    """Raised when the SQL query type is not supported by NanoDB.

    Example: EXPLAIN, TRUNCATE, stored procedures, etc.
    """
    pass


class UnsupportedFeatureError(NanoPyDBError):
    """Raised when a specific SQL feature cannot be translated to NanoDB syntax.

    Example: GROUP BY, aggregate functions, subqueries, transactions, constraints.
    """
    pass


class TranslationError(NanoPyDBError):
    """Raised when a valid SQL query fails during the translation process
    for a reason not covered by more specific exceptions.
    """
    pass


class ConnectionError(NanoPyDBError):
    """Raised when there is a problem with the NanoDB connection."""
    pass


class NoDatabaseSelectedError(NanoPyDBError):
    """Raised when a table operation is attempted without selecting a database first."""
    pass


class DatabaseNotFoundError(NanoPyDBError):
    """Raised when the requested database does not exist."""
    pass


class DatabaseAlreadyExistsError(NanoPyDBError):
    """Raised when trying to create a database that already exists."""
    pass


class TableNotFoundError(NanoPyDBError):
    """Raised when the requested table does not exist in the current database."""
    pass


class TableAlreadyExistsError(NanoPyDBError):
    """Raised when trying to create a table that already exists."""
    pass


class ColumnError(NanoPyDBError):
    """Raised when column names or values are invalid for the table schema."""
    pass
