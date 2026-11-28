"""Shared chart style + DB access for the notebooks.

Colours come from a colour-blind-validated categorical palette; slots are assigned in
fixed order (never cycled). Sequential data uses one blue ramp; diverging uses blue<->red.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.db import get_engine  # noqa: E402

FIG_DIR = ROOT / "docs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

SURFACE = "#fcfcfb"
TEXT = "#0b0b0b"
TEXT_2 = "#52514e"
GRID = "#e4e3df"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
BLUE, ORANGE, AQUA = SERIES[0], SERIES[1], SERIES[2]
NEG = "#e34948"
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#cde2fb", "#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
DIV = LinearSegmentedColormap.from_list("div", ["#e34948", "#f0efec", "#2a78d6"])

_engine = None


def q(sql: str, **params) -> pd.DataFrame:
    """Run a read-only query and return a DataFrame."""
    global _engine
    if _engine is None:
        _engine = get_engine(readonly=True)
    from sqlalchemy import text
    with _engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def setup():
    mpl.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "figure.figsize": (10, 4.2), "figure.dpi": 110,
        "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelcolor": TEXT_2, "text.color": TEXT, "xtick.color": TEXT_2, "ytick.color": TEXT_2,
        "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "lines.linewidth": 2, "lines.markersize": 5,
        "axes.prop_cycle": mpl.cycler(color=SERIES),
        "legend.frameon": False,
    })
    pd.set_option("display.float_format", lambda v: f"{v:,.2f}")
    pd.set_option("display.max_columns", 30)


def money(ax, axis="y"):
    fmt = mpl.ticker.FuncFormatter(lambda v, _: f"R${v/1e6:.1f}M" if abs(v) >= 1e6 else f"R${v/1e3:.0f}K")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def save(fig, name: str):
    fig.tight_layout()
    fig.savefig(FIG_DIR / f"{name}.png", bbox_inches="tight")
