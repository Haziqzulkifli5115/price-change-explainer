"""USD per 1 million tokens, from https://developers.openai.com/api/docs/pricing (read 2026-12-06).
An unknown model is counted at a deliberately high price so the daily cost cap stays safe."""
from decimal import Decimal

PRICES = {
    "gpt-6-luna": (Decimal("0.10"), Decimal("0.50")),
    "gpt-5.6-luna": (Decimal("0.20"), Decimal("1.20")),  # read 2026-12-07
    "gpt-6-sol": (Decimal("2.00"), Decimal("10.00")),  # read 2026-12-07
}
UNKNOWN = (Decimal("5.00"), Decimal("20.00"))


def cost_usd(model: str, tokens_in: int, tokens_out: int) -> Decimal:
    pin, pout = PRICES.get(model, UNKNOWN)
    if pin is None or pout is None:
        pin, pout = UNKNOWN
    return (pin * tokens_in + pout * tokens_out) / Decimal(1_000_000)
