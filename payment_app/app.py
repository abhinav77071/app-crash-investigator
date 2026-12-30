# The payment app: create an order, pay for it, refund it. Every action is written to logs/app.log.
import json
import logging
import sqlite3
from pathlib import Path

from gateway import charge_card

FOLDER = Path(__file__).parent
LOG_FILE = FOLDER / "logs" / "app.log"

LOG_FILE.parent.mkdir(exist_ok=True)
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(funcName)s: %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("payment_app")


def load_config():
    with open(FOLDER / "config.json", encoding="utf-8") as file:
        return json.load(file)


def connect():
    config = load_config()
    conn = sqlite3.connect(FOLDER / config["db_file"])
    conn.row_factory = sqlite3.Row
    return conn


def create_order(customer_id, product_id, quantity):
    config = load_config()
    conn = connect()
    try:
        product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            raise ValueError(f"Product {product_id} not found")
        if product["stock"] < quantity:
            raise ValueError(f"Not enough stock for {product['name']}: have {product['stock']}, need {quantity}")

        price = product["price"] * quantity
        tax = price * config["tax_percent"] // 100
        total = price + tax

        cursor = conn.execute(
            "INSERT INTO orders (customer_id, product_id, quantity, total, status) VALUES (?, ?, ?, ?, ?)",
            (customer_id, product_id, quantity, total, "PENDING"),
        )
        order_id = cursor.lastrowid
        conn.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (quantity, product_id))
        conn.commit()
        log.info("order %s created, product=%s quantity=%s total=%s", order_id, product["name"], quantity, total)
        return order_id
    except Exception:
        log.exception("could not create order, customer=%s product=%s", customer_id, product_id)
        raise
    finally:
        conn.close()


def pay_order(order_id):
    config = load_config()
    conn = connect()
    try:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if order is None:
            raise ValueError(f"Order {order_id} not found")
        if order["total"] > config["max_payment"]:
            raise ValueError(f"Amount {order['total']} is above the limit {config['max_payment']}")

        status = charge_card(order["total"], config["gateway_key"], config["gateway_timeout_ms"])

        conn.execute(
            "INSERT INTO payments (order_id, amount, status) VALUES (?, ?, ?)",
            (order_id, order["total"], status),
        )
        conn.execute("UPDATE orders SET status = 'PAID' WHERE id = ?", (order_id,))
        conn.commit()
        log.info("order %s paid, amount=%s", order_id, order["total"])
        return status
    except Exception:
        log.exception("payment failed for order %s", order_id)
        raise
    finally:
        conn.close()


def refund_order(order_id):
    conn = connect()
    try:
        order = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if order is None or order["status"] != "PAID":
            raise ValueError(f"Order {order_id} is not paid, so it cannot be refunded")

        conn.execute("UPDATE orders SET status = 'REFUNDED' WHERE id = ?", (order_id,))
        conn.execute("UPDATE payments SET status = 'REFUNDED' WHERE order_id = ?", (order_id,))
        conn.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (order["quantity"], order["product_id"]))
        conn.commit()
        log.info("order %s refunded, amount=%s", order_id, order["total"])
    except Exception:
        log.exception("refund failed for order %s", order_id)
        raise
    finally:
        conn.close()
