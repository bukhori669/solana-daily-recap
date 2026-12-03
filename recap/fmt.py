"""Number formatting shared by the thread, video, dashboard data and verifier."""
from __future__ import annotations


def usd(v: float | None) -> str:
    if v is None:
        return "n/a"
    a = abs(v)
    if a >= 1e12:
        return f"${v/1e12:.2f}T"
    if a >= 1e9:
        return f"${v/1e9:.2f}B"
    if a >= 1e6:
        return f"${v/1e6:.1f}M"
    if a >= 1e3:
        return f"${v/1e3:.1f}K"
    return f"${v:,.0f}"


def price(v: float | None) -> str:
    if v is None:
        return "n/a"
    if v >= 1000:
        return f"${v:,.0f}"
    if v >= 1:
        return f"${v:,.2f}"
    if v >= 0.01:
        return f"${v:.4f}"
    # small caps: 3 significant digits
    return f"${v:.3g}"


def pct(v: float | None, signed: bool = True, digits: int = 1) -> str:
    if v is None:
        return "n/a"
    if round(v, digits) == 0:
        v = 0.0  # avoid "-0.0%"
    s = f"{v:+.{digits}f}%" if signed else f"{v:.{digits}f}%"
    return s


def pts(v: float) -> str:
    return f"{abs(v):.1f}"
