"""USD per 1 million tokens, from https://developers.openai.com/api/docs/pricing (read 2026-12-06).
An unknown model is counted at a deliberately high price so the daily cost cap stays safe."""
from decimal import Decimal

PRICES = {
    "gpt-6-luna": (Decimal("0.10"), Decimal("0.50")),
    # TODO(Haziq): fill in gpt-6-sol from the pricing page, with the date you read it.
    "gpt-6-sol": (None, None),
}
UNKNOWN = (Decimal("5.00"), Decimal("20.00"))


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> Decimal:
    pin, pout = PRICES.get(model, UNKNOWN)
    if pin is None or pout is None:
        pin, pout = UNKNOWN
    return (pin * tokens_in + pout * tokens_out) / Decimal(1_000_000)
