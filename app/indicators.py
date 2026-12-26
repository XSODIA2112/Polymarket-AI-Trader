from __future__ import annotations

from math import isfinite


def ema(values: list[float], period: int) -> float | None:
    if period <= 0 or len(values) < period:
        return None
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result


def rsi(values: list[float], period: int = 14) -> float | None:
    if period <= 0 or len(values) <= period:
        return None
    gains, losses = [], []
    for previous, current in zip(values[:-1], values[1:]):
        delta = current - previous
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain else 50.0
    return 100 - (100 / (1 + avg_gain / avg_loss))


def macd_histogram(values: list[float]) -> float | None:
    if len(values) < 35:
        return None
    fast, slow = [], []
    for end in range(26, len(values) + 1):
        fast.append(ema(values[:end], 12))
        slow.append(ema(values[:end], 26))
    macd = [a - b for a, b in zip(fast, slow) if a is not None and b is not None]
    if len(macd) < 9:
        return None
    signal = ema(macd, 9)
    if signal is None:
        return None
    histogram = macd[-1] - signal
    # Suppress tiny floating-point residue (e.g. a perfectly linear price series).
    return 0.0 if abs(histogram) < 1e-12 else histogram


def safe_float(value: object, default: float = 0.0) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
        return number if isfinite(number) else default
    except (TypeError, ValueError):
        return default
