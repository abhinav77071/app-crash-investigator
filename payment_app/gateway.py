# A fake payment company. Real shops call Razorpay or Stripe here.
VALID_KEY = "test_key_123"
REPLY_TIME_MS = 300


class GatewayError(Exception):
    pass


def charge_card(amount, key, timeout_ms):
    if key != VALID_KEY:
        raise GatewayError("401 Unauthorized: gateway rejected the API key")
    if timeout_ms < REPLY_TIME_MS:
        raise GatewayError(f"Timeout: no reply from gateway within {timeout_ms} ms")
    if amount <= 0:
        raise GatewayError(f"400 Bad request: invalid amount {amount}")
    return "SUCCESS"
