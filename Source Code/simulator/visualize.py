"""
visualize.py - Charts for the report and slides (needs matplotlib).

    timeline_chart   - which code the CPU was running at every cycle
    cost_chart       - cost of one interrupt, minimal vs full context save
    sweep_charts     - overhead and completion time vs. timer period
"""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")                 # draw to files, no window needed
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

# colour roles: three colours only, separated by lightness so they stay
# distinguishable in greyscale print and for colour-blind readers
NAVY, TEAL, AMBER = "#1F3A5F", "#2A9D8F", "#E09F3E"
BLUE, AQUA, ORANGE = NAVY, TEAL, AMBER          # role aliases used below
SURFACE, INK, INK2, GRID = "#FFFFFF", "#1B1B1B", "#555555", "#E3E3E3"

BUCKET_COLOR = {"main": BLUE, "isr": AQUA, "entry": ORANGE, "exit": ORANGE}
BUCKET_NAME = {"main": "Main program", "isr": "ISR body", "entry": "Overhead (save / restore)"}


def _style(ax):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _fig(w, h):
    fig, ax = plt.subplots(figsize=(w, h), dpi=150)
    fig.patch.set_facecolor(SURFACE)
    _style(ax)
    return fig, ax


def timeline_chart(cpu, path, title="CPU timeline"):
    """Gantt chart: one row for the main program and one per interrupt source."""
    labels = ["main"] + sorted({seg[3] for seg in cpu.timeline if seg[3] != "main"})
    row = {lab: i for i, lab in enumerate(labels)}
    fig, ax = _fig(10, 0.55 * len(labels) + 1.6)
    for start, end, bucket, lab in cpu.timeline:
        ax.broken_barh([(start, end - start)], (row[lab] - 0.3, 0.6),
                       facecolors=BUCKET_COLOR[bucket], edgecolor=SURFACE, linewidth=1)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(["Main program" if l == "main" else l for l in labels], color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, cpu.cycle)
    ax.set_xlabel("Clock cycle", color=INK2)
    ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold")
    handles = [Patch(color=BLUE, label="Main program"), Patch(color=AQUA, label="ISR body"),
               Patch(color=ORANGE, label="Overhead (ack, vector, save / restore)")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.28 if len(labels) < 4 else -0.18),
              ncol=3, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURFACE, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    return path


def cost_chart(costs: dict, path):
    """Stacked bar: cost of one timer interrupt in each context-save mode,
    split into entry overhead, ISR body and exit overhead."""
    modes = list(costs.keys())
    fig, ax = _fig(9, 2.5)
    for y, mode in enumerate(modes):
        c = costs[mode]
        entry = c["Acknowledge"] + c["Vector fetch"] + c["Save context"]
        parts = [("entry", entry, AMBER), ("ISR body", c["ISR body"], TEAL),
                 ("exit", c["IRET + restore"], AMBER)]
        left = 0
        for name, v, col in parts:
            ax.barh(y, v, left=left, height=0.52, color=col, edgecolor=SURFACE, linewidth=2)
            ax.text(left + v / 2, y, f"{name} {v}" if v >= 8 else str(v), ha="center", va="center",
                    fontsize=9, color="white" if col != AMBER else INK)
            left += v
        ax.text(left + 0.8, y, f"{left} cycles", va="center", fontsize=10, color=INK, fontweight="bold")
    ax.set_yticks(range(len(modes)))
    ax.set_yticklabels([f"{m} save" for m in modes], color=INK)
    ax.invert_yaxis()
    ax.set_xlabel("Clock cycles for one timer interrupt (IRQ0)", color=INK2)
    ax.set_xlim(0, max(sum(c.values()) for c in costs.values()) * 1.15)
    ax.set_title("Cost of one interrupt", loc="left", color=INK, fontsize=12, fontweight="bold")
    ax.legend(handles=[Patch(color=AMBER, label="Overhead (ack + vector + save / IRET + restore)"),
                       Patch(color=TEAL, label="ISR body (useful work)")],
              loc="upper center", bbox_to_anchor=(0.5, -0.38), ncol=2, frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, facecolor=SURFACE, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    return path


def sweep_charts(rows, overhead_path, completion_path, size=(8, 3.7)):
    """Two separate charts (one measure each) from experiments.sweep_timer()."""
    series = {"minimal": NAVY, "full": AMBER}

    # --- overhead % vs period ---
    fig, ax = _fig(*size)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    for mode, col in series.items():
        pts = [(r["period"], r["overhead_pct"]) for r in rows if r["mode"] == mode]
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=col, linewidth=2, marker="o", markersize=4)
        ax.annotate(f"{mode} save", (xs[-1], ys[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", color=INK, fontsize=9)
    ax.set_xlabel("Timer period (cycles between IRQ0 requests)", color=INK2)
    ax.set_ylabel("Overhead, % of all cycles", color=INK2)
    ax.set_ylim(0, 100)
    ax.set_xlim(rows[0]["period"], rows[-1]["period"] + 30)
    ax.set_title("Service overhead vs. interrupt rate", loc="left", color=INK, fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(overhead_path, facecolor=SURFACE, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)

    # --- main program completion time vs period ---
    from matplotlib.ticker import ScalarFormatter
    fig, ax = _fig(*size)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    notes = []
    for mode, col in series.items():
        pts = [(r["period"], r["total_cycles"]) for r in rows if r["mode"] == mode and r["finished"]]
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=col, linewidth=2, marker="o", markersize=4, label=f"{mode} save")
        stuck = [r["period"] for r in rows if r["mode"] == mode and not r["finished"]]
        if stuck:
            ax.axvspan(rows[0]["period"] - 5, max(stuck) + 5, color=col, alpha=0.10, linewidth=0)
            notes.append(f"{mode}: period <= {max(stuck)}")
    ax.axhline(1509, color=INK2, linewidth=1, linestyle="--")
    ax.text(rows[-1]["period"], 1509 * 0.97, "no interrupts: 1509" if size[0] < 6 else "no interrupts: 1509 cycles", ha="right",
            va="top", fontsize=8, color=INK2)
    ax.set_xlabel("Timer period (cycles between IRQ0 requests)", color=INK2)
    ax.set_ylabel("Cycles to finish (log scale)", color=INK2)
    ax.set_yscale("log")
    from matplotlib.ticker import NullFormatter
    ax.set_yticks([1500, 2000, 3000, 5000, 10000, 20000])
    ax.yaxis.set_major_formatter(ScalarFormatter())
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_ylim(1300, 26000)
    ax.set_xlim(rows[0]["period"] - 5, rows[-1]["period"] + 5)
    ax.set_title("Main program completion time vs. interrupt rate" if size[0] >= 6 else "Completion time vs. interrupt rate", loc="left", color=INK,
                 fontsize=12, fontweight="bold", pad=20)
    if notes:
        note = ("Shaded = livelock, main program never finishes (" + "; ".join(notes) + ")"
                if size[0] >= 6 else "Shaded = livelock (never finishes)")
        ax.text(0, 1.01, note,
                transform=ax.transAxes, fontsize=8.5, color=INK2, va="bottom")
    ax.legend(frameon=False, fontsize=9, loc="upper right")
    fig.tight_layout()
    fig.savefig(completion_path, facecolor=SURFACE, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    return overhead_path, completion_path
