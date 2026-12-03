"""World units → something a player can picture. 1 u ≈ 1 inch; a rifle runs ~220 u/s (AK 215, M4 225)."""
M_PER_U = 0.0254
RUN = 220


def metres(u: float) -> str:
    return f"{u * M_PER_U:.0f} m"


def run_s(u: float) -> str:
    s = u / RUN
    return f"{s:.1f} s" if s < 3 else f"{s:.0f} s"


def far(u: float) -> str:
    """'23 m, ~4 s run'"""
    return f"{metres(u)}, ~{run_s(u)} run"
