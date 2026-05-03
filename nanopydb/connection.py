from .parser import SQLParser
from .storage import Storage


class NanoConnection:
    """A connection to a local NanoDB file store.

    Accepts standard SQL, translates it internally, and persists data as
    JSON files on disk.

    Directory layout created under *data_dir*::

        <data_dir>/
        ├── <database>/
        │   ├── _schema.json     ← table definitions
        │   └── <table>.json     ← rows as a JSON array
        └── ...

    Basic usage::

        conn = NanoConnection(data_dir='./mydata')
        conn.execute("CREATE DATABASE school")
        conn.execute("USE school")
        conn.execute("CREATE TABLE students (id INT, name VARCHAR(255), grade FLOAT)")
        conn.execute("INSERT INTO students VALUES (1, 'Alice', 9.5)")
        conn.execute("INSERT INTO students (id, name, grade) VALUES (2, 'Bob', 7.0)")
        rows = conn.execute("SELECT * FROM students WHERE grade > 8.0 ORDER BY grade DESC")
        conn.execute("UPDATE students SET grade = 8.0 WHERE id = 2")
        conn.execute("DELETE FROM students WHERE id = 1")
    """

    def __init__(self, data_dir: str = './nanodb_data'):
        """
        Args:
            data_dir: Directory where database files are stored.
                      Created automatically if it does not exist.
        """
        self._parser = SQLParser()
        self._storage = Storage(data_dir)
        self.data_dir = data_dir

    def execute(self, sql: str):
        """Parse and execute a standard SQL query.

        Returns:
            - ``SELECT`` → list of row dicts
            - ``INSERT`` → the inserted row dict
            - ``UPDATE`` → number of rows updated (int)
            - ``DELETE`` → number of rows deleted (int)
            - DDL (``CREATE``, ``DROP``, ``USE``) → ``None``

        Raises:
            ParseError: The query cannot be parsed.
            UnsupportedQueryError: The query type is not supported.
            UnsupportedFeatureError: The query uses a feature that NanoDB cannot handle.
            NoDatabaseSelectedError: No database has been selected with USE.
            DatabaseNotFoundError / TableNotFoundError: Target does not exist.
        """
        parsed = self._parser.parse(sql)
        s = self._storage

        match parsed['type']:
            case 'SELECT':
                return s.select(
                    table=parsed['table'],
                    columns=parsed['columns'],
                    where=parsed['where'],
                    order_by=parsed['order_by'],
                    limit=parsed['limit'],
                    distinct=parsed['distinct'],
                )
            case 'INSERT':
                return s.insert(
                    table=parsed['table'],
                    columns=parsed['columns'],
                    values=parsed['values'],
                )
            case 'UPDATE':
                return s.update(
                    table=parsed['table'],
                    assignments=parsed['assignments'],
                    where=parsed['where'],
                )
            case 'DELETE':
                return s.delete(
                    table=parsed['table'],
                    where=parsed['where'],
                )
            case 'CREATE_TABLE':
                s.create_table(parsed['table'], parsed['columns'])
            case 'DROP_TABLE':
                s.drop_table(parsed['table'], parsed.get('if_exists', False))
            case 'CREATE_DATABASE':
                s.create_database(parsed['name'])
            case 'DROP_DATABASE':
                s.drop_database(parsed['name'], parsed.get('if_exists', False))
            case 'USE':
                s.use_database(parsed['name'])

        return None

    def translate_only(self, sql: str) -> str:
        """Translate SQL to NanoDB syntax string without executing (for debugging)."""
        from .translator import SQLTranslator
        return SQLTranslator().translate(sql)

    @property
    def current_database(self) -> str | None:
        """The currently selected database, or None."""
        return self._storage.current_database

    def close(self):
        """No-op — JSON files are flushed after every write operation."""
        pass
