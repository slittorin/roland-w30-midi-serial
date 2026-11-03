#!/usr/bin/env python3
"""make_diagrams.py - builds docs/schematic.svg and docs/breadboard.svg for the MIDI-serial-2-USB adapter
and CHECKS that the breadboard layout connects exactly the nets of the schematic.

Run from the project folder (standard library only):
    python -I docs/make_diagrams.py

The design data below (NETLIST, PLACEMENT, WIRES) is the single source of truth.
If you change the design, change it here, run the script (it fails loudly if the layout
and the netlist disagree), then update README.md.
"""
import html
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent

# ----------------------------------------------------------------------------------------------
# 1. DESIGN DATA
# ----------------------------------------------------------------------------------------------
# Schematic netlist. Terminal names: MOD.* = USB-UART module leads, ICn.pin, Rn.pin, Cn.pin,
# D1.A (anode) / D1.K (cathode, striped end), T1/T2 = the two cable-wire holes (1 = DIN pin 4 wire, 2 = DIN pin 5 wire; an optional screw terminal can sit on them).
NETLIST = {
    "+5V":   ["MOD.VCC", "IC1.8", "C1.1", "R2.1", "R4.1"],
    "GND":   ["MOD.GND", "IC1.5", "C1.2"],
    "RXD":   ["MOD.RXD", "IC1.6", "R2.2"],        # opto output -> module RXD (input)
    "TXD":   ["MOD.TXD", "R5.1"],                 # module TXD (output) -> 220 ohm -> DIN pin 5 (send)
    "A4":    ["T1.1", "R1.1"],                    # receive: DIN pin 4 wire
    "LED_A": ["R1.2", "IC1.2", "D1.K"],           # LED anode (after R1), diode cathode (striped end)
    "A5":    ["T1.2", "IC1.3", "D1.A"],           # receive: DIN pin 5 wire = LED cathode, diode anode
    "B4":    ["T2.1", "R4.2"],                    # send: DIN pin 4 wire (source, +5V via 220 ohm)
    "B5":    ["T2.2", "R5.2"],                    # send: DIN pin 5 wire (sink, driven by TXD via 220 ohm)
}
UNUSED = ["IC1.1", "IC1.4", "IC1.7"]            # NC pins - must not be wired to anything

# Breadboard placement: terminal -> hole (column 1..30, row). Rows: a-e = lower half, f-j = upper half,
# 'T-' (top row) / 'T+' (below it) = top power rails. (The IC straddles the centre gap: pins 1-4 in row e, pins 8-5 in row f.)
PLACEMENT = {
    "IC1.1": (14, "e"), "IC1.2": (15, "e"), "IC1.3": (16, "e"), "IC1.4": (17, "e"),
    "IC1.5": (17, "f"), "IC1.6": (16, "f"), "IC1.7": (15, "f"), "IC1.8": (14, "f"),
    "C1.1": (14, "g"), "C1.2": (17, "g"),
    "R2.1": (20, "i"), "R2.2": (16, "i"),
    "R1.1": (9, "d"), "R1.2": (15, "d"),
    "D1.A": (12, "c"), "D1.K": (15, "c"),
    "T1.1": (3, "c"), "T1.2": (4, "c"),
    "R4.1": (26, "j"), "R4.2": (22, "j"),
    "R5.1": (27, "f"), "R5.2": (23, "f"),
    "T2.1": (22, "h"), "T2.2": (23, "h"),
}
# Jumper wires: id, end A, end B, colour, what it carries.  End = hole (col,row) or module lead "MOD.x".
WIRES = [
    ("W1",  "MOD.VCC", (3, "T+"),  "red",    "module VCC (+5 V) to + rail"),
    ("W2",  "MOD.GND", (5, "T-"),  "black",  "module GND to - rail"),
    ("W3",  "MOD.RXD", (16, "j"),  "blue",   "module RXD to 6N138 pin 6 (opto output)"),
    ("W4",  "MOD.TXD", (27, "j"),  "green",  "module TXD to R5 (send)"),
    ("W5",  (14, "T+"), (14, "j"), "red",    "+5 V to 6N138 pin 8"),
    ("W6",  (17, "T-"), (17, "j"), "black",  "GND to 6N138 pin 5"),
    ("W7",  (20, "T+"), (20, "j"), "red",    "+5 V to R2 (pull-up)"),
    ("W8",  (26, "T+"), (26, "i"), "red",    "+5 V to R4"),
    ("W9",  (3, "e"),   (9, "e"),  "orange", "T1 pole 1 (DIN pin 4 wire) to R1"),
    ("W10", (4, "a"),   (12, "a"), "gold",   "T1 pole 2 (DIN pin 5 wire) to diode anode column"),
    ("W11", (12, "b"),  (16, "b"), "gold",   "diode anode column to 6N138 pin 3"),
]
# Loopback-test wires (test 1 only, no W-30): send side feeds the receive side.
LOOPBACK = [
    ("LB1", (22, "f"), (9, "a"), "send DIN pin 4 net to receive DIN pin 4 net"),
    ("LB2", (23, "j"), (12, "e"), "send DIN pin 5 net to receive DIN pin 5 net"),
]

LOWER, UPPER = "abcde", "fghij"


def node_of(hole):
    col, row = hole
    if row in LOWER:
        return ("L", col)
    if row in UPPER:
        return ("U", col)
    return ("R", row)          # a whole rail is one node


def check_design():
    """Union-find over the breadboard; compare with NETLIST. Raises SystemExit on any mismatch."""
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    # one hole = one thing
    used = {}
    for term, hole in PLACEMENT.items():
        if hole in used:
            sys.exit(f"HOLE CONFLICT: {term} and {used[hole]} both at {hole}")
        used[hole] = term
    for wid, a, b, *_ in WIRES:
        for end in (a, b):
            if isinstance(end, tuple) and end[1] not in ("T+", "T-"):
                if end in used:
                    sys.exit(f"HOLE CONFLICT: wire {wid} end {end} already holds {used[end]}")
                used[end] = wid
    for wid, a, b, _ in LOOPBACK:
        for end in (a, b):
            if end in used:
                sys.exit(f"HOLE CONFLICT: loopback {wid} end {end} already holds {used[end]}")

    def endpoint_node(end):
        return ("M", end) if isinstance(end, str) else node_of(end)

    for wid, a, b, *_ in WIRES:
        union(endpoint_node(a), endpoint_node(b))
    # rails are used for +5V / GND only
    # terminal -> node
    term_node = {t: node_of(h) for t, h in PLACEMENT.items()}
    for t in ("MOD.VCC", "MOD.GND", "MOD.RXD", "MOD.TXD"):
        term_node[t] = ("M", t)
    # every net must be one node; different nets must be different nodes
    seen = {}
    for net, terms in NETLIST.items():
        roots = {find(term_node[t]) for t in terms}
        if len(roots) != 1:
            sys.exit(f"NET BROKEN: {net} is split over {len(roots)} breadboard nodes: {terms}")
        root = roots.pop()
        if root in seen:
            sys.exit(f"NETS SHORTED: {net} and {seen[root]} share a breadboard node")
        seen[root] = net
    # NC pins must not share a node with any net
    for t in UNUSED:
        r = find(term_node[t])
        if r in seen:
            sys.exit(f"NC pin {t} is wired into net {seen[r]}")
    # rails: + rail must be the +5V net, - rail the GND net
    if find(("R", "T+")) != find(term_node["IC1.8"]):
        sys.exit("+ rail is not the +5V net")
    if find(("R", "T-")) != find(term_node["IC1.5"]):
        sys.exit("- rail is not the GND net")
    # loopback test: with LB1 + LB2 added the send nets must meet the receive nets (and nothing else)
    for wid, a, b, _ in LOOPBACK:
        union(node_of(a), node_of(b))
    if find(term_node["T2.1"]) != find(term_node["T1.1"]) or find(term_node["T2.2"]) != find(term_node["T1.2"]):
        sys.exit("LOOPBACK does not join B4-A4 and B5-A5")
    if find(term_node["T2.1"]) == find(term_node["T2.2"]):
        sys.exit("LOOPBACK shorts DIN pin 4 to pin 5")
    for net in ("+5V", "GND", "RXD", "TXD", "LED_A"):
        if find(term_node[NETLIST[net][0]]) in (find(term_node["T1.1"]), find(term_node["T1.2"])):
            sys.exit(f"LOOPBACK touches net {net}")
    print("design check OK: breadboard layout == schematic netlist (%d nets, %d wires, %d parts)"
          % (len(NETLIST), len(WIRES), len({t.split('.')[0] for t in PLACEMENT})))


# ----------------------------------------------------------------------------------------------
# 2. SVG helpers
# ----------------------------------------------------------------------------------------------
FONT = "Arial, Helvetica, sans-serif"
COL = {"red": "#d62728", "black": "#1a1a1a", "blue": "#1f77b4", "green": "#2ca02c",
       "orange": "#ff7f0e", "gold": "#d4a017", "violet": "#8e44ad", "grey": "#888",
       "white": "#ffffff", "yellow": "#f2c200"}
# Wire colour of each DIN pin on the owner's cable [C] (stated by the owner, 2026-11-02).
DIN_WIRE = {1: "red", 4: "white", 2: "yellow", 5: "green", 3: "blue"}
# Plug A (receive, T1) [C]: bench test 2026-11-03, a MIDI source (Focusrite OUT) was received with white on pole 1, green on pole 2.
# Plug B (send, T2) [C]: bench test 2026-11-03, the W-30 played a note only after the two wires were swapped: green on pole 1 (pin 4
# side), white on pole 2 (pin 5 side). So plug B is wired the other way round from the owner's list; pins 1-3 of plug B are not recorded.
WIRE_A = {4: "white", 5: "green"}
WIRE_B = {4: "green", 5: "white"}


def esc(s):
    return html.escape(str(s), quote=False)


class Svg:
    def __init__(self, w, h, title):
        self.w, self.h = w, h
        self.p = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
                  f'font-family="{FONT}">', f"<title>{esc(title)}</title>",
                  f'<rect width="{w}" height="{h}" fill="#ffffff"/>']

    def add(self, s):
        self.p.append(s)

    def line(self, x1, y1, x2, y2, stroke="#222", w=2, dash=None, cap="round"):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{w}"{d} stroke-linecap="{cap}"/>')

    def poly(self, pts, stroke="#222", w=2, dash=None, fill="none"):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        s = " ".join(f"{x},{y}" for x, y in pts)
        self.add(f'<polyline points="{s}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"{d} stroke-linejoin="round" stroke-linecap="round"/>')

    def rect(self, x, y, w, h, fill="none", stroke="#222", sw=2, rx=0, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def circle(self, x, y, r, fill="#222", stroke="none", sw=1):
        self.add(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def path(self, d, stroke="#222", w=2, fill="none", dash=None):
        dd = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{w}"{dd} stroke-linecap="round" stroke-linejoin="round"/>')

    def text(self, x, y, s, size=12, anchor="start", fill="#222", weight="normal", style="normal"):
        self.add(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
                 f'font-weight="{weight}" font-style="{style}">{esc(s)}</text>')

    def lines(self, x, y, rows, size=12, gap=17, fill="#222", weight="normal"):
        for i, r in enumerate(rows):
            self.text(x, y + i * gap, r, size=size, fill=fill, weight=weight)

    def save(self, name):
        (OUT / name).write_text("\n".join(self.p) + "\n</svg>\n", encoding="utf-8")
        print("wrote", OUT / name)


# ----------------------------------------------------------------------------------------------
# 3. SCHEMATIC
# ----------------------------------------------------------------------------------------------
def res_h(s, x, y, name, val, bands=None, w=56):
    s.rect(x - w / 2, y - 9, w, 18, fill="#fff", stroke="#222", sw=2)
    s.text(x, y - 15, name, 12, "middle", weight="bold")
    s.text(x, y + 28, val, 12, "middle")


def res_v(s, x, y, name, val, w=56):
    s.rect(x - 9, y - w / 2, 18, w, fill="#fff", stroke="#222", sw=2)
    s.text(x + 16, y - 2, name, 12, weight="bold")
    s.text(x + 16, y + 13, val, 12)


def dot(s, x, y):
    s.circle(x, y, 4, "#222")


def gnd(s, x, y):
    s.line(x, y, x, y + 10)
    s.line(x - 12, y + 10, x + 12, y + 10)
    s.line(x - 8, y + 15, x + 8, y + 15)
    s.line(x - 4, y + 20, x + 4, y + 20)


def vcc(s, x, y, label="+5 V"):
    s.line(x, y, x, y - 14)
    s.line(x - 10, y - 14, x + 10, y - 14, w=3)
    s.text(x, y - 20, label, 12, "middle", weight="bold", fill="#b00020")


def terminal(s, x, y, w, h, title, poles):
    s.rect(x, y, w, h, fill="#dbe9f7", stroke="#1f4e79", sw=2, rx=4)
    s.text(x + w / 2, y - 8, title, 12, "middle", weight="bold")
    for py, lab in poles:
        s.circle(x + w - 12, py, 8, "#fff", "#1f4e79", 2)
        s.line(x + w - 17, py - 3, x + w - 7, py + 3, "#1f4e79", 1.5)
        s.text(x + 10, py + 5, lab, 12, weight="bold")


def schematic():
    s = Svg(1400, 900, "MIDI-serial-2-USB schematic")
    s.text(24, 34, "MIDI-serial-2-USB for the Roland W-30 - schematic", 22, weight="bold")
    s.text(24, 56, "5 V TTL UART (31 250 baud, 8N1)  <->  MIDI current loop.  Dashed parts are optional.  Colours in [brackets] are wire/lead colours.", 12, fill="#444")

    # ---------------- rails --------------
    RAIL = 130
    s.line(720, RAIL, 1100, RAIL, "#b00020", 3)
    s.text(740, RAIL - 10, "+5 V  (module VCC, red lead)", 12, fill="#b00020", weight="bold")

    # ---------------- receive ----------------
    s.text(70, 160, "RECEIVE  (W-30 MIDI OUT  ->  PC)", 14, weight="bold", fill="#1f4e79")
    terminal(s, 70, 205, 64, 240, "J1 = T1", [(250, "4"), (410, "5")])
    s.text(70, 466, "DIN-IN stub: cut MIDI cable, half A", 11, fill="#444")
    s.text(70, 481, "plug end -> W-30 MIDI OUT socket", 11, fill="#444")
    s.text(70, 500, f"pin 4 wire colour: {WIRE_A[4]}", 11, fill="#444")
    s.text(70, 516, f"pin 5 wire colour: {WIRE_A[5]}", 11, fill="#444")
    # R1
    s.line(134 - 12 + 12, 250, 222, 250)
    res_h(s, 250, 250, "R1", "220 Ω")
    s.line(278, 250, 360, 250)
    dot(s, 360, 250)
    # diode D1 vertical, cathode (bar) up
    s.line(360, 250, 360, 296)
    s.path("M 344 336 L 376 336 L 360 308 Z", "#222", 2, "#fff")    # triangle pointing up = anode at bottom
    s.line(344, 306, 376, 306, "#222", 3)                           # cathode bar at the top
    s.line(360, 336, 360, 410)
    s.text(338, 318, "D1", 12, "end", weight="bold")
    s.text(338, 334, "1N4148 or 1N4001", 11, "end")
    s.text(338, 352, "STRIPED end = cathode (K),", 11, "end", fill="#b00020", weight="bold")
    s.text(338, 367, "up, toward 6N138 pin 2", 11, "end", fill="#b00020", weight="bold")
    s.line(134, 410, 500, 410)
    dot(s, 360, 410)
    s.line(360, 250, 500, 250)
    # 6N138 box
    s.rect(500, 205, 160, 250, fill="#f4f4f4", stroke="#222", sw=2.5, rx=4)
    s.text(580, 192, "IC1  6N138  (DIP-8)", 13, "middle", weight="bold")
    # LED symbol (vertical, anode top): drawn between y=300 and y=360 inside the box
    s.line(540, 250, 540, 300)
    s.path("M 526 300 L 554 300 L 540 326 Z", "#222", 2, "#fff")
    s.line(526, 328, 554, 328, "#222", 3)
    s.line(540, 328, 540, 410)
    s.path("M 560 308 L 580 296 M 560 322 L 580 310", "#222", 1.5)
    s.text(590, 300, "LED", 11)
    s.text(600, 372, "output stage", 11, "middle")
    s.text(600, 386, "(open collector)", 11, "middle")
    for y, lab in ((250, "2"), (410, "3")):
        s.text(508, y - 6, lab, 12, weight="bold")
    # right pins
    for y, lab, note in ((250, "8", "Vcc"), (290, "7", "NC"), (330, "6", "Vo"), (410, "5", "GND")):
        s.text(646, y - 6, lab, 12, "end", weight="bold")
        s.text(636, y + 14, note, 10, "end", fill="#555")
    s.text(508, 440, "pins 1 and 4: NC", 10, fill="#555")
    s.line(660, 250, 700, 250)
    dot(s, 700, 250)
    s.line(700, 250, 700, RAIL)
    dot(s, 700, RAIL)
    s.line(700, RAIL, 720, RAIL, "#b00020", 3)
    s.line(660, 290, 676, 290)
    s.text(682, 294, "x", 12, fill="#555")
    s.line(660, 330, 790, 330)
    dot(s, 780, 330)
    s.line(780, 330, 780, 277)
    res_v(s, 780, 250, "R2", "270 Ω", w=56)
    s.line(780, 222, 780, RAIL)
    dot(s, 780, RAIL)
    s.line(660, 410, 700, 410)
    s.line(700, 410, 700, 470)
    gnd(s, 700, 470)
    # decoupling C1 (near pin 8 / pin 5): from rail down to its own ground symbol
    s.line(860, RAIL, 860, 170)
    s.line(844, 170, 876, 170, "#222", 3)
    s.line(844, 182, 876, 182, "#222", 3)
    s.line(860, 182, 860, 214)
    gnd(s, 860, 214)
    dot(s, 860, RAIL)
    s.text(888, 172, "C1  100 nF", 12, weight="bold")
    s.text(888, 188, "decoupling, mounted at pins 8 / 5", 11, fill="#444")
    # RXD to module
    s.line(790, 330, 1100, 330, COL["blue"], 3)
    s.text(850, 322, "RXD  (opto output, idles high)", 12, fill=COL["blue"], weight="bold")

    # ---------------- send ----------------
    s.text(70, 560, "SEND  (PC  ->  W-30 MIDI IN)", 14, weight="bold", fill="#1f4e79")
    terminal(s, 70, 605, 64, 160, "J2 = T2", [(650, "4"), (730, "5")])
    s.text(70, 786, "DIN-OUT stub: cut MIDI cable, half B", 11, fill="#444")
    s.text(70, 801, "plug end -> W-30 MIDI IN socket", 11, fill="#444")
    s.text(70, 820, f"pin 4 wire colour: {WIRE_B[4]}", 11, fill="#444")
    s.text(70, 836, f"pin 5 wire colour: {WIRE_B[5]}", 11, fill="#444")
    s.line(134, 650, 222, 650)
    res_h(s, 250, 650, "R4", "220 Ω")
    s.line(278, 650, 360, 650)
    s.line(360, 650, 360, 612)
    vcc(s, 360, 612)
    s.line(134, 730, 222, 730)
    res_h(s, 250, 730, "R5", "220 Ω")
    s.line(278, 730, 1100, 730, COL["green"], 3)
    s.text(350, 722, "TXD  (module output, idles high)", 12, fill=COL["green"], weight="bold")
    # optional buffer
    s.rect(560, 668, 300, 132, fill="none", stroke="#888", sw=1.5, rx=6, dash="6 5")
    s.text(572, 686, "optional buffer (Variant B): 74HCT125N gate 1", 11, fill="#555", weight="bold")
    s.path("M 640 706 L 640 754 L 690 730 Z", "#888", 2, "#fff", dash="5 4")
    s.text(600, 722, "pin 2 (A)", 10, fill="#555")
    s.text(702, 722, "pin 3 (Y)", 10, fill="#555")
    s.text(572, 776, "pin 1 (/OE) and pin 7 -> GND, pin 14 -> +5 V;", 10, fill="#555")
    s.text(572, 789, "unused inputs and /OE pins -> GND. Fit only if needed.", 10, fill="#555")

    # ---------------- module ----------------
    s.rect(1100, 95, 260, 700, fill="#eef7ee", stroke="#2d6a2d", sw=2.5, rx=6)
    s.text(1230, 82, "USB-UART module", 14, "middle", weight="bold")
    s.text(1230, 198, "FT232RNL, switch at 5 V", 12, "middle")
    s.text(1230, 214, "(Electrokit 41035670 =", 11, "middle", fill="#444")
    s.text(1230, 228, "Waveshare USB TO TTL (D))", 11, "middle", fill="#444")
    pins = ((RAIL, "VCC  [red]", COL["red"]), (330, "RXD  [blue]  (input)", COL["blue"]),
            (730, "TXD  [green]  (output)", COL["green"]), (760, "GND  [black]", COL["black"]))
    for y, lab, c in pins:
        s.circle(1100, y, 7, c)
        s.text(1114, y + 4, lab, 12, weight="bold")
    s.line(1100, 760, 1060, 760, COL["black"], 3)
    s.line(1060, 760, 1060, 780)
    gnd(s, 1060, 780)
    s.text(1114, 790, "USB-A plug -> Windows 11 PC (COM port)", 11, fill="#444")
    s.text(1114, 440, "Lead colours per Waveshare wiki;", 11, fill="#444")
    s.text(1114, 455, "check them on your own module.", 11, fill="#444")

    # ---------------- explanation box ----------------
    s.rect(560, 505, 520, 150, fill="#fffbe6", stroke="#c9a227", sw=1.5, rx=6)
    s.text(574, 526, "How it works", 13, weight="bold")
    s.lines(574, 546, [
        "Receive: the W-30 sources current from its pin 4 through its own resistors into",
        "R1 + the 6N138 LED (pin 2 -> 3).  Current flowing = logic 0 = start bit: the output",
        "transistor pulls pin 6 LOW.  No current = idle = pin 6 pulled HIGH by R2.",
        "Send: TXD low (start bit) sinks about 5 mA through R5, the W-30 input LED and R4",
        "from +5 V; TXD high stops the current.  No common ground with the W-30 (MIDI is isolated).",
        "D1 only protects the LED against reverse current (cable plugged the wrong way).",
    ], size=11, gap=17)
    s.save("schematic.svg")


# ----------------------------------------------------------------------------------------------
# 4. BREADBOARD
# ----------------------------------------------------------------------------------------------
DX, X0 = 30, 230
ROWY = {"T-": 160, "T+": 184, "j": 232, "i": 257, "h": 282, "g": 307, "f": 332,
        "e": 408, "d": 433, "c": 458, "b": 483, "a": 508, "B-": 560, "B+": 584}
NCOLS = 30


def hx(col):
    return X0 + (col - 1) * DX


def hy(row):
    return ROWY[row]


def hole_xy(h):
    return hx(h[0]), hy(h[1])


def resistor(s, h1, h2, name, val, bands, label_below=False, label_dx=0):
    (x1, y), (x2, _) = hole_xy(h1), hole_xy(h2)
    xm = (x1 + x2) / 2
    s.line(x1, y, x2, y, "#9a9a9a", 2.5)
    s.rect(xm - 22, y - 7, 44, 14, fill="#e7d3a0", stroke="#8b7a4a", sw=1, rx=6)
    for i, c in enumerate(bands):
        bx = xm - 15 + i * 9
        s.rect(bx, y - 7, 4, 14, fill=c, stroke="none", sw=0)
    s.circle(x1, y, 3.5, "#555")
    s.circle(x2, y, 3.5, "#555")
    s.text(xm + label_dx, y + (24 if label_below else -11), f"{name} {val}", 11, "middle", weight="bold")


def breadboard(loopback=False):
    W, H = 1380, 1000
    s = Svg(W, H, "MIDI-serial-2-USB on a breadboard" + (" - loopback test" if loopback else ""))
    s.text(24, 26, ("MIDI-serial-2-USB - LOOPBACK TEST (no W-30 connected): add the two violet wires LB1 and LB2" if loopback else
                    "MIDI-serial-2-USB - breadboard layout (top view; use the row letters and column numbers printed on YOUR board)"), 20, weight="bold")
    s.text(24, 46, "Lines drawn in the colour of the module lead = that lead + the male-male jumper that extends it. Use any colour for the jumper; the LEAD colour is what you must match.", 12, fill="#444")

    # board
    bx0, bx1 = X0 - 45, hx(NCOLS) + 45
    s.rect(bx0, 128, bx1 - bx0, 484, fill="#f3f0e6", stroke="#b8b09a", sw=2, rx=10)
    # rails
    s.line(bx0 + 14, ROWY["T-"] - 12, bx1 - 14, ROWY["T-"] - 12, "#1f77b4", 2)
    s.line(bx0 + 14, ROWY["T+"] + 12, bx1 - 14, ROWY["T+"] + 12, "#d62728", 2)
    s.text(bx0 + 6, ROWY["T+"] + 4, "+", 16, "middle", fill="#d62728", weight="bold")
    s.text(bx0 + 6, ROWY["T-"] + 5, "−", 16, "middle", fill="#1f77b4", weight="bold")
    s.line(bx0 + 14, ROWY["B-"] - 12, bx1 - 14, ROWY["B-"] - 12, "#1f77b4", 1, dash="3 4")
    s.line(bx0 + 14, ROWY["B+"] + 12, bx1 - 14, ROWY["B+"] + 12, "#d62728", 1, dash="3 4")
    s.text(bx0 + 6, ROWY["B-"] + 5, "−", 16, "middle", fill="#1f77b4", weight="bold")
    s.text(bx0 + 6, ROWY["B+"] + 4, "+", 16, "middle", fill="#d62728", weight="bold")
    s.text(bx1 - 20, 574, "bottom rails: not used", 10, "end", fill="#999")
    # holes
    for c in range(1, NCOLS + 1):
        for r in "abcdefghij":
            s.rect(hx(c) - 3, hy(r) - 3, 6, 6, fill="#3a3a3a", stroke="none", sw=0)
        if c % 6 != 0:
            for r in ("T+", "T-", "B+", "B-"):
                s.rect(hx(c) - 3, hy(r) - 3, 6, 6, fill="#3a3a3a", stroke="none", sw=0)
        s.text(hx(c), 214, str(c), 9, "middle", fill="#777")
        s.text(hx(c), 530, str(c), 9, "middle", fill="#777")
    for r in "abcdefghij":
        s.text(X0 - 24, hy(r) + 4, r, 11, "middle", fill="#555", weight="bold")
    # centre gap
    s.rect(bx0 + 10, 349, bx1 - bx0 - 20, 42, fill="#e2ddcc", stroke="none", sw=0)
    s.text(bx1 - 24, 374, "centre gap", 10, "end", fill="#999")
    s.text(bx0 + 24, 362, "rows f-j: joined per column", 10, fill="#777")
    s.text(bx0 + 24, 374, "rows a-e: joined per column", 10, fill="#777")
    s.text(bx0 + 24, 386, "the two halves are NOT joined", 10, fill="#b00020")

    # ---------- loopback test wires (dashed; drawn first so the IC body covers them) ----------
    for wid, a, b, desc in (LOOPBACK if loopback else []):
        (x1, y1), (x2, y2) = hole_xy(a), hole_xy(b)
        s.path(f"M {x1} {y1} C {x1} {y1 + 90} {x2} {y2 - 90} {x2} {y2}", COL["violet"], 3, dash="8 6")
        s.circle(x1, y1, 4, COL["violet"], "#fff", 1)
        s.circle(x2, y2, 4, COL["violet"], "#fff", 1)
    if loopback:
        s.text(hx(19) + 10, 372, "LB1 and LB2 (violet) = loopback test only", 11, fill=COL["violet"], weight="bold")

    # ---------- IC1 ----------
    xa, xb = hx(14) - 14, hx(17) + 14
    s.rect(xa, 343, xb - xa, 54, fill="#262626", stroke="#000", sw=1.5, rx=3)
    s.path(f"M {xa} 364 A 6 6 0 0 1 {xa} 376", "#ddd", 2, "none")      # notch on the left = pin 1 side (bottom-left)
    for i, c in enumerate((14, 15, 16, 17)):
        s.line(hx(c), 397, hx(c), hy("e"), "#aaa", 3)
        s.line(hx(c), 343, hx(c), hy("f"), "#aaa", 3)
        s.text(hx(c), 390, str(i + 1), 10, "middle", fill="#fff", weight="bold")
        s.text(hx(c), 356, str(8 - i), 10, "middle", fill="#fff", weight="bold")
    s.text((xa + xb) / 2 + 4, 374, "6N138", 13, "middle", fill="#fff", weight="bold")
    s.text(xa - 16, 374, "IC1", 11, "end", weight="bold")
    # pin function labels
    for c, lab in ((15, "2 anode"), (16, "3 cathode")):
        pass

    # ---------- C1 ----------
    (x1, y1), (x2, _) = hole_xy(PLACEMENT["C1.1"]), hole_xy(PLACEMENT["C1.2"])
    s.line(x1, y1, x1 + 10, y1 - 8, "#9a9a9a", 2.5)
    s.line(x2, y1, x2 - 10, y1 - 8, "#9a9a9a", 2.5)
    s.rect((x1 + x2) / 2 - 17, y1 - 20, 34, 26, fill="#f0b43c", stroke="#9a6d10", sw=1.5, rx=10)
    s.text((x1 + x2) / 2, y1 - 3, "104", 10, "middle", weight="bold")
    s.rect((x1 + x2) / 2 - 36, y1 - 38, 72, 15, fill="#f3f0e6", stroke="none", sw=0, rx=3)
    s.text((x1 + x2) / 2, y1 - 26, "C1 100 nF", 11, "middle", weight="bold")
    s.circle(x1, y1, 3.5, "#555")
    s.circle(x2, y1, 3.5, "#555")

    # ---------- resistors ----------
    red, brown, violet, gold = "#d62728", "#7b4a1e", "#7e3f98", "#c9a227"
    resistor(s, PLACEMENT["R2.2"], PLACEMENT["R2.1"], "R2", "270Ω", [red, violet, brown, gold])
    resistor(s, PLACEMENT["R1.1"], PLACEMENT["R1.2"], "R1", "220Ω", [red, red, brown, gold])
    resistor(s, PLACEMENT["R4.2"], PLACEMENT["R4.1"], "R4", "220Ω", [red, red, brown, gold], label_below=True, label_dx=20)
    resistor(s, PLACEMENT["R5.2"], PLACEMENT["R5.1"], "R5", "220Ω", [red, red, brown, gold])

    # ---------- diode D1 (anode col 12 -> cathode/stripe col 15) ----------
    (xa_, ya), (xk, _) = hole_xy(PLACEMENT["D1.A"]), hole_xy(PLACEMENT["D1.K"])
    s.line(xa_, ya, xk, ya, "#9a9a9a", 2.5)
    xm = (xa_ + xk) / 2
    s.rect(xm - 16, ya - 6, 32, 12, fill="#2b2b2b", stroke="#000", sw=1, rx=3)
    s.rect(xm + 8, ya - 6, 7, 12, fill="#e8e8e8", stroke="#000", sw=1)            # stripe on the cathode side
    s.circle(xa_, ya, 3.5, "#555")
    s.circle(xk, ya, 3.5, "#555")
    s.text(xm - 4, ya - 11, "D1", 11, "middle", weight="bold")
    s.rect(hx(17) + 6, ya - 8, 196, 16, fill="#f3f0e6", stroke="none", sw=0, rx=3)
    s.text(hx(17) + 12, ya + 4, "← STRIPE end (K) = column 15", 10, fill="#b00020", weight="bold")
    s.text(xa_ - 8, ya + 4, "A", 10, "end", fill="#333", weight="bold")

    # ---------- cable-wire holes (screw terminals are optional and not drawn) ----------
    def wire_holes(hole1, hole2, wires):
        (x1, y1), (x2, y2) = hole_xy(hole1), hole_xy(hole2)
        s.circle(x1, y1, 4, COL[wires[4]], "#555", 1.2)
        s.circle(x2, y2, 4, COL[wires[5]], "#555", 1.2)
    wire_holes(PLACEMENT["T1.1"], PLACEMENT["T1.2"], WIRE_A)
    wire_holes(PLACEMENT["T2.1"], PLACEMENT["T2.2"], WIRE_B)

    # ---------- jumper wires ----------
    def wire_path(a, b, c, bow=0):
        (x1, y1), (x2, y2) = a, b
        if abs(x1 - x2) < 1 or abs(y1 - y2) < 1:
            return f"M {x1} {y1} L {x2} {y2}"
        return f"M {x1} {y1} C {x1} {y1 + (y2 - y1) * 0.6 + bow} {x2} {y2 - (y2 - y1) * 0.6 + bow} {x2} {y2}"

    mod_lead = {"MOD.VCC": (300, 118), "MOD.GND": (330, 118), "MOD.RXD": (360, 118), "MOD.TXD": (390, 118)}
    lead_col = {"MOD.VCC": "red", "MOD.GND": "black", "MOD.RXD": "blue", "MOD.TXD": "green"}

    def end_xy(e):
        if isinstance(e, str):
            return mod_lead[e]
        return hole_xy(e)

    labels = []
    for wid, a, b, colour, desc in WIRES:
        pa, pb = end_xy(a), end_xy(b)
        c = COL[lead_col[a]] if isinstance(a, str) else COL[colour]
        if wid in ("W9", "W10", "W11"):
            # flat wires in one row: draw as a straight line with a small arch so they read as jumpers
            (x1, y1), (x2, y2) = pa, pb
            xm = (x1 + x2) / 2
            s.path(f"M {x1} {y1} Q {xm} {y1 - 10} {x2} {y2}", c, 4)
        else:
            s.path(wire_path(pa, pb, c), c, 4)
        s.circle(pa[0], pa[1], 4.5, c, "#fff", 1)
        s.circle(pb[0], pb[1], 4.5, c, "#fff", 1)
        labels.append((wid, pa, pb))
    # wire id tags
    for wid, pa, pb in labels:
        xm, ym = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
        if wid in ("W9", "W10"):
            ym -= 12
        if wid == "W11":
            ym += 13
        if wid == "W3":
            xm, ym = pb[0] - 26, 247
        if wid == "W4":
            xm, ym = pb[0] + 16, 245
        if wid in ("W1", "W2"):
            xm, ym = pb[0] + 14, pb[1] - 16
        if wid in ("W5", "W6", "W7", "W8"):
            xm, ym = pb[0] + 15, 200
        s.rect(xm - 13, ym - 9, 26, 14, fill="#fff", stroke="#999", sw=0.8, rx=3)
        s.text(xm, ym + 2, wid, 10, "middle", weight="bold")

    # ---------- USB-UART module ----------
    s.rect(240, 70, 190, 48, fill="#eef7ee", stroke="#2d6a2d", sw=2, rx=5)
    s.text(335, 90, "USB-UART module (FT232RNL)", 11, "middle", weight="bold")
    s.text(335, 106, "switch = 5 V; USB-A to the PC", 10, "middle", fill="#444")
    for k, lab in (("MOD.VCC", "VCC red"), ("MOD.GND", "GND black"), ("MOD.RXD", "RXD blue"), ("MOD.TXD", "TXD green")):
        x, y = mod_lead[k]
        s.circle(x, y, 5, COL[lead_col[k]], "#fff", 1)
    s.text(300, 64, "red", 10, "middle", fill=COL["red"], weight="bold")
    s.text(330, 64, "black", 10, "middle", weight="bold")
    s.text(360, 64, "blue", 10, "middle", fill=COL["blue"], weight="bold")
    s.text(390, 64, "green", 10, "middle", fill=COL["green"], weight="bold")

    # ---------- DIN cable stubs (not in the loopback drawing) ----------
    def plug(x, y, label):
        s.circle(x, y, 22, "#d0d0d0", "#555", 2)
        for dx, dy in ((-14, 4), (-7, -8), (0, -12), (7, -8), (14, 4)):
            s.circle(x + dx, y + dy, 2.6, "#444")
        s.text(x, y + 40, label, 11, "middle", weight="bold")

    if not loopback:
        (t1x, t1y) = hole_xy(PLACEMENT["T1.1"])
        t1b = hole_xy(PLACEMENT["T1.2"])[0]
        for pin, d in ((4, f"M 100 {t1y - 6} L 120 {t1y} L {t1x} {t1y}"),
                       (5, f"M 100 {t1y + 6} L 120 {t1y + 12} L {t1b} {t1y + 12} L {t1b} {t1y}")):
            s.path(d, "#555", 6)
            s.path(d, COL[WIRE_A[pin]], 4)
        for k, pin in enumerate((4, 5)):
            s.text(24, t1y + 76 + 15 * k, f"pin {pin} wire: {WIRE_A[pin]}", 10, fill="#222")
        s.lines(24, t1y + 106, ["wire ends go straight into", "holes 3c (white), 4c (green)"], 10, 13, "#2f6fb5")
        plug(60, t1y, "DIN plug A")
        s.text(24, t1y + 58, "-> W-30 MIDI OUT socket", 10, fill="#444")
        (t2x, t2y) = hole_xy(PLACEMENT["T2.2"])
        t2a = hole_xy(PLACEMENT["T2.1"])[0]
        for pin, d in ((5, f"M {bx1 + 70} {t2y - 6} L {bx1 + 50} {t2y} L {t2x} {t2y}"),
                       (4, f"M {bx1 + 70} {t2y + 6} L {bx1 + 50} {t2y + 12} L {t2a} {t2y + 12} L {t2a} {t2y}")):
            s.path(d, "#555", 6)
            s.path(d, COL[WIRE_B[pin]], 4)
        for k, pin in enumerate((4, 5)):
            s.text(bx1 + 40, t2y + 76 + 15 * k, f"pin {pin} wire: {WIRE_B[pin]}", 10, fill="#222")
        s.lines(bx1 + 40, t2y + 106, ["wire ends go straight into", "holes 22h (green), 23h (white)"], 10, 13, "#2f6fb5")
        plug(bx1 + 95, t2y, "DIN plug B")
        s.text(bx1 + 40, t2y + 58, "-> W-30 MIDI IN socket", 10, fill="#444")

    # ---------- legend / notes ----------
    ly = 640
    if loopback:
        s.rect(24, ly, W - 48, 250, fill="#fafafa", stroke="#ccc", sw=1, rx=8)
        s.text(40, ly + 24, "Loopback test - what it proves and how to run it", 14, weight="bold")
        s.lines(40, ly + 50, [
            "Purpose: prove the whole chain (USB driver, COM port, 31 250 baud, 6N138, resistors, wiring) before the W-30 is involved.",
            "1. Build the normal layout first. Do NOT plug any cable wires into holes 3c, 4c, 22h, 23h for this test.",
            "2. Add LB1: column 22 row f (T2 pole 1 net)  to  column 9 row a (T1 pole 1 net).   Add LB2: column 23 row j (T2 pole 2 net)  to  column 12 row e (T1 pole 2 net).",
            "3. Open PuTTY on the COM port at 31250, 8 data bits, no parity, 1 stop bit, no flow control, local echo OFF. Plug in USB.",
            "4. Type some characters. Each character you type travels  TXD -> R5 -> loop -> 6N138 -> RXD  and appears on the screen ONLY if the circuit works.",
            "5. Nothing appears: first re-check the baud rate and that local echo is OFF; then swap the module ends of W3 and W4 (blue and green leads); then check the diode stripe and R2 (270 \u03a9).",
            "6. Done: remove LB1 and LB2 before connecting the W-30.",
        ], size=12, gap=26)
        s.save("breadboard_loopback.svg")
        return
    s.rect(24, ly, W - 48, 330, fill="#fafafa", stroke="#ccc", sw=1, rx=8)
    s.text(40, ly + 24, "Read this before you plug anything in", 14, weight="bold")
    s.lines(40, ly + 48, [
        "1. DIODE D1: the STRIPED end (cathode, K) goes into column 15 - the column that also holds R1's right end and 6N138 pin 2.",
        "    The plain end (anode, A) goes into column 12 - the column that holds W10, W11 and the pin-3 side of the 6N138 LED.",
        "    So the diode lies across LED pins 2 and 3 pointing 'backwards' and normally does nothing; it only protects the LED if the cable is plugged in reversed.",
        "    Stripe colour: typically silver/white on a black 1N4001 body, black on the orange glass of a 1N4148 (unverified for your batch). Whatever the colour: stripe = cathode.",
        "2. 6N138: notch or dot = pin 1 side. With the notch on the left, pins 1-4 run left to right along the lower row (e), pins 8-5 along the upper row (f), pin 8 above pin 1.",
        "3. Resistor bands (4-band carbon film): 220 \u03a9 = red red brown gold; 270 \u03a9 = red violet brown gold. Check each one with the multimeter before it goes in.",
        "4. Module leads (Waveshare wiki): VCC red, GND black, TXD green, RXD blue. Measure red to black = 5 V before connecting anything else (module switch must be on 5 V).",
        "5. Cable wires go straight into the holes: plug A: white into 3c, green into 4c. Plug B: green into 22h, white into 23h (bench-verified; B is wired the other way round).",
        "6. Rails: only the TOP rails are used (+ = red line, \u2212 = blue line). If your board has split rails, use the half that W1, W2 and W5-W8 can all reach.",
        "7. Not connected: 6N138 pins 1, 4 and 7; DIN pins 1 (red), 2 (yellow), 3 (blue); the cable shield. There is no ground connection to the W-30.",
        "Hole-by-hole table: README.md section 5.   Regenerate the drawings and re-check the layout with:  python -I docs/make_diagrams.py",
    ], size=12, gap=26)
    s.save("breadboard.svg")


def din_pins():
    """DIN-5 (180 degree) plug seen from the pin end: pins on an arc in the order 1-4-2-5-3 [I] general knowledge."""
    import math
    W, H = 260, 240
    s = Svg(W, H, "MIDI DIN-5 plug - pin positions seen from the front")
    cx, cy, rs, rp = 130, 120, 105, 68
    s.circle(cx, cy, rs, fill="#f2f2f2", stroke="#222", sw=3)
    s.circle(cx, cy, rs - 14, fill="#fff", stroke="#999", sw=1)
    s.rect(cx - 12, cy + rs - 20, 24, 30, fill="#fff", stroke="#222", sw=2)          # keyway notch at the bottom
    s.line(cx - 11, cy + rs - 20, cx + 11, cy + rs - 20, stroke="#fff", w=4, cap="butt")
    for n, ang in {1: 180, 4: 135, 2: 90, 5: 45, 3: 0}.items():
        x, y = cx + rp * math.cos(math.radians(ang)), cy - rp * math.sin(math.radians(ang))
        c = DIN_WIRE[n]
        s.circle(round(x, 1), round(y, 1), 15, fill=COL[c], stroke="#222", sw=2)
        s.text(round(x, 1), round(y + 5, 1), str(n), 15, "middle", fill="#222" if c in ("white", "yellow") else "#fff", weight="bold")
    s.save("din_pins.svg")


def hole_table():
    rows = ["| Part / wire | Hole(s) | Joined to |", "|---|---|---|"]
    names = {"IC1": "6N138 (DIP-8)", "C1": "C1 100 nF", "R1": "R1 220 Ω", "R2": "R2 270 Ω",
             "R4": "R4 220 Ω", "R5": "R5 220 Ω", "D1": "D1 diode", "T1": "T1 cable wires (optional screw terminal)", "T2": "T2 cable wires (optional screw terminal)"}
    order = ["IC1", "C1", "R1", "R2", "R4", "R5", "D1", "T1", "T2"]
    for ref in order:
        items = [(t, h) for t, h in PLACEMENT.items() if t.split(".")[0] == ref]
        if ref == "IC1":
            txt = "pins 1-4 in cols 14-17 row e; pins 8-5 in cols 14-17 row f (pin 1 at column 14, lower row)"
            net = "-"
            rows.append(f"| {names[ref]} | {txt} | pins 1, 4, 7 not connected |")
            continue
        holes = ", ".join(f"{t.split('.')[1]} @ {h[0]}{h[1]}" for t, h in items)
        rows.append(f"| {names[ref]} | {holes} | |")
    for wid, a, b, c, d in WIRES:
        fa = a if isinstance(a, str) else (f"rail {a[1]} col {a[0]}" if a[1] in ("T+", "T-") else f"{a[0]}{a[1]}")
        fb = b if isinstance(b, str) else (f"rail {b[1]} col {b[0]}" if b[1] in ("T+", "T-") else f"{b[0]}{b[1]}")
        rows.append(f"| {wid} ({c}) | {fa} ↔ {fb} | {d} |")
    return "\n".join(rows)


if __name__ == "__main__":
    check_design()
    schematic()
    breadboard()
    breadboard(loopback=True)
    din_pins()
    if "--table" in sys.argv:
        print(hole_table())
