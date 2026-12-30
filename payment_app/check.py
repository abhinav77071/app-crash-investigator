# Health check: buys 2 keyboards, pays, refunds, and checks every number. Exit code 0 means healthy.
import sys

from app import connect, create_order, pay_order, refund_order

EXPECTED_TOTAL = 2360  # 2 keyboards x 1000, plus 18% tax


def read_one(sql, value):
    conn = connect()
    try:
        return conn.execute(sql, (value,)).fetchone()[0]
    finally:
        conn.close()


def run_checks():
    results = []

    def check(name, passed, detail=""):
        results.append((name, passed, detail))

    step = "create order"
    try:
        stock_before = read_one("SELECT stock FROM products WHERE id = ?", 1)
        order_id = create_order(customer_id=1, product_id=1, quantity=2)
        check("create order", True)

        total = read_one("SELECT total FROM orders WHERE id = ?", order_id)
        check("order total is correct", total == EXPECTED_TOTAL, f"expected {EXPECTED_TOTAL}, got {total}")

        stock_after = read_one("SELECT stock FROM products WHERE id = ?", 1)
        check("stock goes down by 2", stock_after == stock_before - 2, f"before {stock_before}, after {stock_after}")

        step = "pay order"
        pay_order(order_id)
        status = read_one("SELECT status FROM orders WHERE id = ?", order_id)
        check("order becomes PAID", status == "PAID", f"status is {status}")

        paid = read_one("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE order_id = ?", order_id)
        check("customer is charged once", paid == EXPECTED_TOTAL, f"expected {EXPECTED_TOTAL}, charged {paid}")

        step = "refund order"
        refund_order(order_id)
        stock_end = read_one("SELECT stock FROM products WHERE id = ?", 1)
        check("refund returns the stock", stock_end == stock_before, f"started {stock_before}, ended {stock_end}")
    except Exception as error:
        check(step, False, f"{type(error).__name__}: {error}")

    return results


if __name__ == "__main__":
    results = run_checks()
    for name, passed, detail in results:
        if passed:
            print("PASS ", name)
        else:
            print("FAIL ", name, "-", detail)

    healthy = all(passed for name, passed, detail in results)
    print("APP IS HEALTHY" if healthy else "APP IS BROKEN")
    sys.exit(0 if healthy else 1)
