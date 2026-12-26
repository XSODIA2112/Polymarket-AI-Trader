from __future__ import annotations

from typing import Any

from .indicators import ema, macd_histogram, rsi, safe_float


def analyze(
    market: dict[str, Any],
    token_id: str,
    outcome: str,
    prices: list[float],
    book: dict[str, Any],
    min_confidence: float,
    max_spread: float,
) -> dict[str, Any] | None:
    if len(prices) < 35:
        return None
    current = prices[-1]
    if not 0.01 < current < 0.99:
        return None

    bids = sorted(
        (x for x in book.get("bids", []) if isinstance(x, dict)),
        key=lambda x: safe_float(x.get("price")),
        reverse=True,
    )
    asks = sorted(
        (x for x in book.get("asks", []) if isinstance(x, dict)),
        key=lambda x: safe_float(x.get("price")),
    )
    if not bids or not asks:
        return None

    bid, ask = safe_float(bids[0].get("price")), safe_float(asks[0].get("price"))
    if bid <= 0 or ask <= 0 or ask < bid:
        return None
    spread = ask - bid
    if spread > max_spread:
        return None

    bid_depth = sum(max(0.0, safe_float(x.get("size"))) for x in bids[:5])
    ask_depth = sum(max(0.0, safe_float(x.get("size"))) for x in asks[:5])
    total_depth = bid_depth + ask_depth
    imbalance = (bid_depth - ask_depth) / total_depth if total_depth else 0.0

    fast, slow = ema(prices, 9), ema(prices, 21)
    strength, macd = rsi(prices), macd_histogram(prices)
    if fast is None or slow is None or strength is None or macd is None:
        return None

    # Transparent heuristic score; it is not a probability of profit.
    trend = 1 if fast > slow else (-1 if fast < slow else 0)
    momentum = 1 if macd > 0 else (-1 if macd < 0 else 0)
    rsi_vote = 1 if 50 <= strength <= 70 else (-1 if strength < 45 or strength > 78 else 0)
    book_vote = 1 if imbalance > 0.12 else (-1 if imbalance < -0.12 else 0)

    score = trend * 30 + momentum * 25 + rsi_vote * 15 + book_vote * 15
    # Strong book pressure adds weight only in its actual direction.
    if imbalance > 0.25:
        score += 15
    elif imbalance < -0.25:
        score -= 15

    confidence = min(95.0, 50.0 + abs(score) * 0.5)
    action = "WAIT"
    if confidence >= min_confidence and score >= 55:
        action = f"BUY {outcome.upper()}"
    elif confidence >= min_confidence and score <= -55:
        action = f"EXIT {outcome.upper()} (if held)"

    recent_low = min(prices[-12:])
    recent_high = max(prices[-12:])
    is_buy = action.startswith("BUY")
    is_exit = action.startswith("EXIT")
    reference = ask if is_buy else bid
    risk = max(
        reference - recent_low if is_buy else recent_high - reference,
        0.015,
    )
    stop = max(0.01, reference - risk) if is_buy else min(0.99, reference + risk)
    target1 = min(0.99, reference + risk * 1.5) if is_buy else None
    target2 = min(0.99, reference + risk * 2.0) if is_buy else None

    reasons = [
        f"EMA9 {'above' if trend > 0 else 'below' if trend < 0 else 'equal to'} EMA21",
        f"MACD histogram {'positive' if macd > 0 else 'negative' if macd < 0 else 'neutral'}",
        f"RSI {strength:.1f}",
        f"Top-5 book imbalance {imbalance:+.2f}",
        f"Spread {spread:.3f}",
    ]
    return {
        "market": market.get("question", "Untitled market"),
        "slug": market.get("slug", ""),
        "token_id": token_id,
        "outcome": outcome,
        "action": action,
        "confidence": round(confidence, 1),
        "price": round(current, 4),
        "entry": round(ask, 4) if is_buy else None,
        "exit_price": round(bid, 4) if is_exit else None,
        "stop": round(stop, 4),
        "target1": round(target1, 4) if target1 is not None else None,
        "target2": round(target2, 4) if target2 is not None else None,
        "spread": round(spread, 4),
        "imbalance": round(imbalance, 3),
        "rsi": round(strength, 1),
        "reasons": reasons,
    }
