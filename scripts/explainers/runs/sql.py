"""Every row shown in sql-join.html, and what sheet-sql.html says of safe statements. In memory only.

Statements that delete or drop are not run here: those lines of the sheet stand on the SQLite documentation.
"""

import sqlite3

print("sqlite", sqlite3.sqlite_version)
db = sqlite3.connect(":memory:", isolation_level=None)
db.executescript("""
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, item TEXT NOT NULL);
INSERT INTO customers VALUES (1,'Olena'),(2,'Taras'),(3,'Iryna');
INSERT INTO orders VALUES (10,1,'tea'),(11,1,'cake'),(12,2,'coffee'),(13,NULL,'juice');
CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT, price INTEGER, genre TEXT);
INSERT INTO books VALUES (1,'The Salt Orchard',320,'novel'),(2,'Night Ferry',180,'novel'),
  (3,'Paper Compass',410,'travel');
""")


def q(s: str) -> None:
    print(">", " ".join(s.split()))
    try:
        c = db.execute(s)
    except sqlite3.Error as e:
        print("   ERROR", e)
        return
    if c.description:
        print("  ", [d[0] for d in c.description])
    for r in c:
        print("  ", r)
    if c.rowcount >= 0:
        print("   changed", c.rowcount)


ON = "ON orders.customer_id = customers.id"
for s in [
    f"SELECT customers.name, orders.item FROM customers JOIN orders {ON}",
    f"SELECT customers.name, orders.item FROM customers LEFT JOIN orders {ON}",
    "SELECT count(*) FROM customers JOIN orders",
    "SELECT NULL = 1, NULL = NULL, NULL IS NULL",
    f"SELECT customers.name FROM customers LEFT JOIN orders {ON} WHERE orders.id IS NULL",
    f"SELECT customers.name, count(*), count(orders.id) FROM customers LEFT JOIN orders {ON} "
    "GROUP BY customers.id, customers.name",
    "BEGIN",
    "UPDATE books SET price = 1 WHERE id = 1",
    "SELECT price FROM books WHERE id = 1",
    "ROLLBACK",
    "SELECT price FROM books WHERE id = 1",
    "ROLLBACK",
    "SELECT count(*) FROM books WHERE genre = 'novel'",
    "UPDATE books SET price = price + 10 WHERE genre = 'novel'",
    "CREATE TABLE books_copy AS SELECT * FROM books",
    "SELECT count(*) FROM books_copy",
    "ALTER TABLE books ADD COLUMN pages INTEGER",
    "ALTER TABLE books RENAME COLUMN pages TO sheets",
    "SELECT title FROM books WHERE sheets IS NULL ORDER BY price DESC LIMIT 2",
    "SELECT genre, count(*) AS books, max(price) AS dearest FROM books GROUP BY genre",
    "CREATE INDEX books_price ON books (price)",
    "EXPLAIN QUERY PLAN SELECT id FROM books WHERE price = 330",
]:
    q(s)

print("== added")
O = "ORDER BY customers.id, orders.id"
for s in [
    f"SELECT customers.name, orders.item FROM customers JOIN orders {ON} {O}",
    f"SELECT customers.name, orders.item FROM customers LEFT JOIN orders {ON} {O}",
    f"SELECT customers.name FROM customers LEFT JOIN orders {ON} WHERE orders.id = NULL",
    f"SELECT customers.name, count(*), count(orders.id) FROM customers LEFT JOIN orders {ON} "
    "GROUP BY customers.id, customers.name ORDER BY customers.id",
    "INSERT INTO books_copy VALUES (9, 'Lost and Found', 90, 'novel')",
    "INSERT INTO books (id, title, price, genre) SELECT * FROM books_copy WHERE id NOT IN (SELECT id FROM books)",
    "SELECT count(*) FROM books",
]:
    q(s)
import tempfile, pathlib  # noqa: E402
copy = pathlib.Path(tempfile.mkdtemp()) / "copy.db"
db.execute(f"VACUUM INTO '{copy}'")
print("copy.db holds", sqlite3.connect(copy).execute("SELECT count(*) FROM books").fetchone())
