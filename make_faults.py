# Makes 20 broken copies of the payment app and saves the right answers.
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
APP = ROOT / "payment_app"
INCIDENTS = ROOT / "incidents"

# Each fault changes one file (old text to new text) or runs one database command (sql).
FAULTS = [
    {"file": "config.json", "old": "test_key_123", "new": "old_key_999",
     "answer": "gateway_key in config.json is wrong"},
    {"file": "config.json", "old": "2000", "new": "50",
     "answer": "gateway_timeout_ms in config.json is too short"},
    {"file": "config.json", "old": '"tax_percent": 18', "new": '"tax_percent": 8',
     "answer": "tax_percent in config.json is 8 but should be 18"},
    {"file": "config.json", "old": "shop.db", "new": "shop_old.db",
     "answer": "db_file in config.json points to the wrong database file"},
    {"file": "app.py", "old": "price + tax", "new": "price - tax",
     "answer": "create_order in app.py subtracts tax instead of adding it"},
    {"file": "app.py", "old": "stock = stock - ?", "new": "stock = stock + ?",
     "answer": "create_order in app.py increases stock instead of reducing it"},
    {"file": "app.py", "old": "status = 'PAID'", "new": "status = 'PENDING'",
     "answer": "pay_order in app.py never marks the order as PAID"},
    {"file": "gateway.py", "old": "REPLY_TIME_MS = 300", "new": "REPLY_TIME_MS = 5000",
     "answer": "the payment gateway became slow, 5000 ms; the config timeout did not change"},
    {"sql": "ALTER TABLE products RENAME COLUMN stock TO stock_count",
     "answer": "the stock column in the products table was renamed to stock_count"},
    {"sql": "UPDATE products SET price = 0 WHERE id = 1",
     "answer": "the price of product 1 (Keyboard) in the database is 0"},

    # 10 new faults. The agent was never tuned on these.
    {"file": "config.json", "old": "100000", "new": "1000",
     "answer": "max_payment in config.json is 1000 but should be 100000"},
    {"file": "app.py", "old": '(order["quantity"], order["product_id"])', "new": '(1, order["product_id"])',
     "answer": "refund_order in app.py returns only 1 item to stock instead of the full quantity"},
    {"file": "app.py", "old": '(order_id, order["total"], status)', "new": '(order_id, order["total"] * 2, status)',
     "answer": "pay_order in app.py saves double the amount in payments"},
    {"file": "app.py", "old": "// 100", "new": "// 10",
     "answer": "create_order in app.py divides tax by 10 instead of 100"},
    {"file": "app.py", "old": 'product["price"] * quantity', "new": 'product["price"]',
     "answer": "create_order in app.py ignores the quantity when it calculates the price"},
    {"file": "app.py", "old": "(quantity, product_id)", "new": "(product_id, quantity)",
     "answer": "create_order in app.py swaps quantity and product_id, so stock of the wrong product goes down"},
    {"file": "gateway.py", "old": "test_key_123", "new": "test_key_456",
     "answer": "the payment gateway changed its key to test_key_456; the config key did not change"},
    {"sql": "ALTER TABLE payments RENAME TO payments_old",
     "answer": "the payments table was renamed to payments_old"},
    {"sql": "UPDATE products SET stock = 0 WHERE id = 1",
     "answer": "the stock of product 1 (Keyboard) in the database is 0"},
    {"sql": "CREATE TRIGGER keep_pending AFTER UPDATE OF status ON orders WHEN NEW.status = 'PAID' "
            "BEGIN UPDATE orders SET status = 'PENDING' WHERE id = NEW.id; END",
     "answer": "a trigger called keep_pending in the database changes PAID orders back to PENDING"},
]


def run(script, folder):
    return subprocess.run([sys.executable, script], cwd=folder, capture_output=True, text=True)


def plant_fault(fault, folder):
    if "sql" in fault:
        conn = sqlite3.connect(folder / "shop.db")
        conn.execute(fault["sql"])
        conn.commit()
        conn.close()
    else:
        path = folder / fault["file"]
        text = path.read_text(encoding="utf-8")
        if text.count(fault["old"]) != 1:
            raise ValueError(f"Expected {fault['old']} exactly once in {fault['file']}")
        path.write_text(text.replace(fault["old"], fault["new"]), encoding="utf-8")


answers = {}
for number, fault in enumerate(FAULTS, start=1):
    name = f"incident_{number:02d}"
    folder = INCIDENTS / name

    # 1. Fresh copy of the healthy app
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(APP, folder, ignore=shutil.ignore_patterns("shop.db", "logs", "__pycache__", "temp*"))
    run("setup_db.py", folder)

    # 2. Customers use the healthy app, then we break it, then customers come again
    run("traffic.py", folder)
    plant_fault(fault, folder)
    run("traffic.py", folder)

    # 3. Make sure it is really broken, and save the right answer
    result = run("check.py", folder)
    status = "BROKEN" if result.returncode == 1 else "PROBLEM: still healthy"
    print(name, status)
    answers[name] = fault["answer"]

(ROOT / "answers.json").write_text(json.dumps(answers, indent=2), encoding="utf-8")
print("Saved", len(answers), "answers in answers.json")