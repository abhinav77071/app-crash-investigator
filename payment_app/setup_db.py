# Creates the database with sample data. Run it once, or again to reset everything.
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "shop.db"


def create_database():
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price INTEGER, stock INTEGER)")
    conn.execute(
        "CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER, "
        "quantity INTEGER, total INTEGER, status TEXT)"
    )
    conn.execute("CREATE TABLE payments (id INTEGER PRIMARY KEY, order_id INTEGER, amount INTEGER, status TEXT)")

    customers = [(1, "Asha"), (2, "Ravi"), (3, "Meera")]
    products = [(1, "Keyboard", 1000, 500), (2, "Mouse", 500, 500), (3, "Monitor", 9000, 500)]
    conn.executemany("INSERT INTO customers VALUES (?, ?)", customers)
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    create_database()
    print("Database ready:", DB_PATH)
