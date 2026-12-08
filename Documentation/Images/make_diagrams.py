"""Draw the diagrams of chapter 2 (System Overview) with matplotlib.

    python Documentation/Images/make_diagrams.py

writes components.png, events.png, events_subnetwork.png, event_structure.png
and event_structure_subnetwork.png next to this file.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = Path(__file__).resolve().parent

BLUE, GREEN, YELLOW, ORANGE, PURPLE, GREY, RED = (
    "#dae8fc", "#d5e8d4", "#fff2cc", "#ffe6cc", "#e1d5e7", "#f5f5f5", "#f8cecc")
EDGE = {BLUE: "#6c8ebf", GREEN: "#82b366", YELLOW: "#d6b656", ORANGE: "#d79b00",
        PURPLE: "#9673a6", GREY: "#666666", RED: "#b85450", "white": "#333333", "#cdeb8b": "#82b366"}
FONT = "DejaVu Sans"


def canvas(width, height, title):
    fig, ax = plt.subplots(figsize=(width / 100, height / 100), dpi=100)
    ax.set_xlim(0, width)
    ax.set_ylim(height, 0)            # y grows downwards, like a drawing
    ax.axis("off")
    fig.subplots_adjust(0, 0, 1, 1)
    ax.text(width / 2, 30, title, ha="center", va="center", fontsize=17, family=FONT)
    return fig, ax


def box(ax, x, y, w, h, text="", color="white", rounded=0.0, bold=False, size=10.5,
        lw=1.2, valign="center", dashed=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=%g" % rounded,
                                facecolor=color, edgecolor=EDGE.get(color, "#333333"),
                                linewidth=lw, linestyle="--" if dashed else "-"))
    if text:
        ty = y + h / 2 if valign == "center" else y + 14
        ax.text(x + w / 2 if valign == "center" else x + 8, ty, text,
                ha="center" if valign == "center" else "left", va="center",
                fontsize=size, family=FONT, fontweight="bold" if bold else "normal")


def arrow(ax, points, color="black", dashed=False, label=None, label_at=None, lw=1.6):
    """A polyline arrow through `points`; the head is at the last point."""
    for (x1, y1), (x2, y2) in zip(points[:-2], points[1:-1]):
        ax.plot([x1, x2], [y1, y2], color=color, lw=lw, linestyle="--" if dashed else "-",
                solid_capstyle="butt")
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>", mutation_scale=14,
                                 color=color, lw=lw, linestyle="--" if dashed else "-",
                                 shrinkA=0, shrinkB=0))
    if label:
        x, y = label_at
        ax.text(x, y, label, ha="center", va="center", fontsize=9.5, family=FONT,
                color="black", bbox=dict(facecolor="white", edgecolor="none", pad=1.5))


def save(fig, name):
    fig.savefig(HERE / name, dpi=100, facecolor="white")
    plt.close(fig)
    print("wrote", name)


# --- components -----------------------------------------------------------------

def components():
    fig, ax = canvas(920, 640, "PyQSys components")
    groups = [
        (60, "Tools and extensions", BLUE,
         [["Statistics", "Plots and CSV", ".pqs format", "Mermaid diagrams"]],
         ["pyqsys.statistics", "pyqsys.plot", "pyqsys.lang", "pyqsys.utilities"]),
        (200, "Core", GREEN,
         [["QueueSystem", "Scheduler", "QueueNetwork"], ["Customer", "Distribution", "Discipline"]],
         None),
        (370, "Nodes  (all derive from Node)", YELLOW,
         [["Generator", "Queue", "PSQueue", "SubNetwork"], ["FlowSplitter", "Router", "SectionEdge"]],
         None),
        (540, "Examples", ORANGE, [["examples/  (16 scripts)", "Test_pqs_files/  (.pqs models)",
                                    "notebooks/"]], None),
    ]
    for top, title, color, rows, notes in groups:
        height = 40 + 50 * len(rows) + (14 if notes else 0)
        box(ax, 30, top, 860, height, title, color, size=11, bold=True, valign="top")
        for r, row in enumerate(rows):
            width = 190 if len(row) == 4 else 250
            gap = (800 - width * len(row)) / max(len(row) - 1, 1)
            for i, name in enumerate(row):
                x = 60 + i * (width + gap)
                y = top + 34 + 50 * r
                main = name == "QueueSystem"
                box(ax, x, y, width, 36, name, "white", rounded=8 if main else 2,
                    bold=main, lw=2 if main else 1.1)
                if notes:
                    ax.text(x + width / 2, y + 48, notes[i], ha="center", va="center",
                            fontsize=8.5, family="DejaVu Sans Mono", color="#444444")
    save(fig, "components.png")


# --- event management -------------------------------------------------------------

def system_box(ax, x, y, w):
    """QueueSystem holding the Scheduler and the QueueNetwork."""
    box(ax, x - 8, y - 8, w + 16, 106, color=BLUE)
    box(ax, x, y, w / 2, 45, "Scheduler")
    box(ax, x + w / 2, y, w / 2, 45, "QueueNetwork")
    box(ax, x, y + 45, w, 45, "QueueSystem", bold=True)


def events():
    fig, ax = canvas(640, 360, "Event management")
    system_box(ax, 190, 70, 260)
    box(ax, 170, 280, 300, 50, "Node", GREEN)
    arrow(ax, [(182, 115), (95, 115), (95, 305), (170, 305)],
          label="calls event_enter()\nor event_generate()", label_at=(95, 215))
    arrow(ax, [(255, 170), (255, 280)], label="calls the node\nfor its event", label_at=(255, 225))
    arrow(ax, [(385, 280), (385, 170)], label="schedule()\nnew event", label_at=(385, 225))
    arrow(ax, [(470, 305), (550, 305), (550, 115), (458, 115)], color="#1f3fbf",
          label="send_to_next()\n(the customer)", label_at=(550, 215))
    save(fig, "events.png")


def events_subnetwork():
    fig, ax = canvas(590, 520, "Event management in a sub-network")
    system_box(ax, 165, 70, 260)
    box(ax, 145, 270, 300, 50, "SubNetwork", YELLOW, valign="top")
    box(ax, 300, 280, 135, 30, "QueueNetwork")
    box(ax, 145, 430, 300, 50, "Node inside the sub-network", GREEN)
    # between the QueueSystem and the sub-network
    arrow(ax, [(157, 115), (70, 115), (70, 295), (145, 295)], dashed=True,
          label="event_enter()", label_at=(70, 205))
    arrow(ax, [(230, 170), (230, 270)], label="EVENT_DISPATCH\n_SUB_NT", label_at=(230, 220))
    arrow(ax, [(365, 270), (365, 170)], label="schedule()\nwrapped event", label_at=(365, 220))
    arrow(ax, [(445, 295), (530, 295), (530, 115), (433, 115)], color="#1f3fbf", dashed=True,
          label="send_to_next()\n(the customer\nleaves the\nsub-network)", label_at=(530, 205))
    # between the sub-network and its inner node
    arrow(ax, [(145, 310), (70, 310), (70, 455), (145, 455)],
          label="event_enter()\nor event_generate()", label_at=(70, 385))
    arrow(ax, [(230, 320), (230, 430)], label="the original\nevent", label_at=(230, 375))
    arrow(ax, [(365, 430), (365, 320)], label="schedule()", label_at=(365, 375))
    arrow(ax, [(445, 455), (530, 455), (530, 310), (445, 310)], color="#1f3fbf",
          label="send_to_next()", label_at=(530, 385))
    save(fig, "events_subnetwork.png")


# --- event structure ------------------------------------------------------------------

FIELDS = [("time", YELLOW, 120), ("type", GREEN, 120), ("customer", PURPLE, 120),
          ("queue", BLUE, 120), ("additional_data", GREY, 280)]


def event_row(ax, x, y, labels=None, colors=None, sizes=None):
    """One event: its five fields. Returns the x of the customer and queue fields."""
    centers = {}
    for name, color, w in FIELDS:
        text = labels.get(name, name) if labels else name
        box(ax, x, y, w, 70, text if name != "additional_data" else "", (colors or {}).get(name, color),
            size=(sizes or {}).get(name, 10.5))
        centers[name] = x + w / 2
        if name == "additional_data":
            centers["data_x"] = x
        x += w
    return centers


def pill(ax, cx, y, text):
    box(ax, cx - 115, y, 230, 40, text, "white", rounded=20)


def event_structure():
    fig, ax = canvas(840, 300, "Event structure")
    c = event_row(ax, 20, 120)
    ax.text(c["data_x"] + 140, 155, "additional_data\n(empty)", ha="center", va="center",
            fontsize=10.5, family=FONT)
    pill(ax, 400, 60, "QueueSystem")
    pill(ax, 400, 230, "Node  (the queue field)")
    arrow(ax, [(c["customer"], 100), (c["customer"], 120)])
    arrow(ax, [(c["queue"], 120), (c["queue"], 100)])
    arrow(ax, [(c["customer"], 190), (c["customer"], 230)])
    arrow(ax, [(c["queue"], 230), (c["queue"], 190)])
    save(fig, "event_structure.png")


def event_structure_subnetwork():
    fig, ax = canvas(840, 440, "Event of a node inside a sub-network")
    pill(ax, 400, 55, "QueueSystem")
    outer = event_row(ax, 20, 115, labels={"type": "EVENT_DISPATCH\n_SUB_NT", "queue": "the\nSubNetwork"},
                      sizes={"type": 8.5})
    x = outer["data_x"]
    ax.text(x + 140, 128, "additional_data", ha="center", va="center", fontsize=10, family=FONT)
    box(ax, x + 15, 145, 125, 32, "original type", "#cdeb8b", size=9.5)
    box(ax, x + 140, 145, 125, 32, "inner node", RED, size=9.5)
    pill(ax, 400, 225, "SubNetwork")
    inner = event_row(ax, 20, 285, labels={"type": "original type", "queue": "inner node"},
                      colors={"type": "#cdeb8b", "queue": RED})
    ax.text(inner["data_x"] + 140, 320, "additional_data\n(empty)", ha="center", va="center",
            fontsize=10.5, family=FONT)
    pill(ax, 400, 390, "Node inside the sub-network")
    for top, bottom in ((95, 115), (185, 225), (265, 285), (355, 390)):
        arrow(ax, [(outer["customer"], top), (outer["customer"], bottom)])
        arrow(ax, [(outer["queue"], bottom), (outer["queue"], top)])
    save(fig, "event_structure_subnetwork.png")


if __name__ == "__main__":
    components()
    events()
    events_subnetwork()
    event_structure()
    event_structure_subnetwork()
