# Pretends to be customers: places and pays for 30 orders, so the log has real activity in it.
import random

from app import create_order, pay_order


def run_traffic(count=30):
    random.seed(7)  # same customers every time, so results can be compared
    paid = 0
    failed = 0
    for _ in range(count):
        try:
            order_id = create_order(
                customer_id=random.randint(1, 3),
                product_id=random.randint(1, 3),
                quantity=random.randint(1, 3),
            )
            pay_order(order_id)
            paid += 1
        except Exception:
            failed += 1
    return paid, failed


if __name__ == "__main__":
    paid, failed = run_traffic()
    print(f"Paid: {paid}, Failed: {failed}")
