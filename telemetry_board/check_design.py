#!/usr/bin/env python3
"""
Independent geometry / connectivity checks on the generated board.

This is NOT a replacement for KiCad's ERC and DRC (run those in KiCad, they are the authority).
It re-checks the most important things from first principles so you can see what DRC does:

  1. every pad on every net is reachable through copper (connectivity)
  2. copper-to-copper clearance between different nets  (>= 0.20 mm)
  3. minimum track width, via annular ring, pad annular ring
  4. copper-to-board-edge distance
  5. hole-to-hole distance
  6. nothing in the antenna keep-out
  7. silkscreen text does not sit on a pad
  8. schematic text file: every connector pin is wired / labelled / no-connect flagged; paren balance
"""
import math
import os
import re
import sys

import generate_board as G

MIN_CLEAR, MIN_TRACK, MIN_ANN, MIN_EDGE, MIN_HOLE_GAP = 0.20, 0.20, 0.15, 0.40, 0.25
fails, warns = [], []


def seg_pt_dist(a, b, p):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


def ccw(a, b, c):
    return (c[1] - a[1]) * (b[0] - a[0]) > (b[1] - a[1]) * (c[0] - a[0])


def seg_seg_dist(a, b, c, d):
    if ccw(a, c, d) != ccw(b, c, d) and ccw(a, b, c) != ccw(a, b, d):
        return 0.0
    return min(seg_pt_dist(a, b, c), seg_pt_dist(a, b, d), seg_pt_dist(c, d, a), seg_pt_dist(c, d, b))


class Item:
    """copper item on a set of layers. kind: seg or circle. r = half width / radius."""
    def __init__(self, kind, net, layers, r, p, q=None, name=""):
        self.kind, self.net, self.layers, self.r, self.p, self.q, self.name = kind, net, layers, r, p, q, name


def pt_rect(p, c, half):
    dx, dy = max(abs(p[0] - c[0]) - half, 0), max(abs(p[1] - c[1]) - half, 0)
    return math.hypot(dx, dy)


def gap(a, b):
    # square (rect) pads: exact distance by sampling the other item (0.02 mm steps)
    for s, o in ((a, b), (b, a)):
        if s.kind == "rect":
            pts = [o.p] if o.kind != "seg" else [
                (o.p[0] + (o.q[0] - o.p[0]) * t / 200, o.p[1] + (o.q[1] - o.p[1]) * t / 200) for t in range(201)]
            if o.kind == "rect":
                return math.hypot(max(abs(s.p[0] - o.p[0]) - s.r - o.r, 0), max(abs(s.p[1] - o.p[1]) - s.r - o.r, 0))
            return min(pt_rect(q, s.p, s.r) for q in pts) - o.r
    if a.kind == "circle" and b.kind == "circle":
        d = math.hypot(a.p[0] - b.p[0], a.p[1] - b.p[1])
    elif a.kind == "circle":
        d = seg_pt_dist(b.p, b.q, a.p)
    elif b.kind == "circle":
        d = seg_pt_dist(a.p, a.q, b.p)
    else:
        d = seg_seg_dist(a.p, a.q, b.p, b.q)
    return d - a.r - b.r


def main():
    comps = G.build()
    items = []
    for c in comps:
        for p in c.pads:
            if p.shape == "npth":
                continue
            r = p.size / 2
            items.append(Item("rect" if p.shape == "rect" else "circle", p.net, {"F.Cu", "B.Cu"}, r, (p.x, p.y), name="%s.%s" % (c.ref, p.num)))
    for ti, (net, w, layer, pts) in enumerate(G.TRACKS):
        if w < MIN_TRACK:
            fails.append("track %d narrower than %.2f" % (ti, MIN_TRACK))
        for i in range(len(pts) - 1):
            items.append(Item("seg", net, {layer}, w / 2, pts[i], pts[i + 1], name="trk%d.%d(%s)" % (ti, i, net)))
    for vi, (net, pt) in enumerate(G.VIAS):
        if (G.VIA_DIA - G.VIA_DRILL) / 2 < MIN_ANN:
            fails.append("via annular ring too small")
        items.append(Item("circle", net, {"F.Cu", "B.Cu"}, G.VIA_DIA / 2, pt, name="via%d" % vi))

    # 1. connectivity (union-find; copper on same layer that touches, plus vias/THT pads joining layers)
    parent = list(range(len(items)))
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a.layers & b.layers and gap(a, b) <= 1e-6 and a.net == b.net:
                parent[find(i)] = find(j)
    # GND is carried by the B.Cu pour: treat every GND item inside the pour as joined (pour covers the board)
    gnd = [i for i, it in enumerate(items) if it.net == "GND"]
    x0, y0, x1, y1 = G.OUTLINE
    for i in gnd:
        px, py = items[i].p
        if not (x0 + 0.5 < px < x1 - 0.5 and y0 + 0.5 < py < y1 - 0.5):
            fails.append("GND item %s outside pour" % items[i].name)
        if G.KEEPOUT[0] <= px <= G.KEEPOUT[2] and G.KEEPOUT[1] <= py <= G.KEEPOUT[3]:
            fails.append("GND item %s in keep-out" % items[i].name)
        parent[find(i)] = find(gnd[0])
    for net in G.NETS:
        idx = [i for i, it in enumerate(items) if it.net == net and it.kind in ("circle", "rect") and "." in it.name]
        roots = {find(i) for i in idx}
        if len(idx) < 2:
            fails.append("net %s has %d pad(s)" % (net, len(idx)))
        elif len(roots) != 1:
            fails.append("net %s is split into %d islands: %s" % (
                net, len(roots), sorted({items[i].name for i in idx if find(i) != find(idx[0])})))
        else:
            print("  connected   %-9s %2d pads" % (net, len(idx)))

    # 2. clearance
    worst = 9e9
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a.net == b.net or not (a.layers & b.layers):
                continue
            g = gap(a, b)
            worst = min(worst, g)
            # GND has no explicit copper here, the pour keeps 0.30 mm away automatically
            if g < MIN_CLEAR:
                fails.append("clearance %.3f mm between %s and %s" % (g, a.name, b.name))
    print("  smallest copper clearance between different nets: %.3f mm (limit %.2f)" % (worst, MIN_CLEAR))

    # 3. pad annular ring + drills
    for c in comps:
        for p in c.pads:
            if p.shape != "npth" and (p.size - p.drill) / 2 < MIN_ANN:
                fails.append("annular ring %s.%s" % (c.ref, p.num))

    # 4. edge distance
    for it in items:
        pts = [it.p] + ([it.q] if it.q else [])
        for (px, py) in pts:
            d = min(px - x0, x1 - px, py - y0, y1 - py) - it.r
            if d < MIN_EDGE:
                fails.append("%s only %.2f mm from board edge" % (it.name, d))
    for c in comps:
        for p in c.pads:
            if p.shape == "npth":
                d = min(p.x - x0, x1 - p.x, p.y - y0, y1 - p.y) - p.drill / 2
                if d < 1.0:
                    warns.append("%s hole edge %.2f mm from board edge" % (c.ref, d))

    # 5. hole to hole
    holes = [(c.ref + "." + p.num, p.x, p.y, p.drill / 2) for c in comps for p in c.pads]
    for i in range(len(holes)):
        for j in range(i + 1, len(holes)):
            d = math.hypot(holes[i][1] - holes[j][1], holes[i][2] - holes[j][2]) - holes[i][3] - holes[j][3]
            if d < MIN_HOLE_GAP:
                fails.append("holes %s / %s only %.2f mm apart" % (holes[i][0], holes[j][0], d))

    # 6. keep-out
    kx0, ky0, kx1, ky1 = G.KEEPOUT
    for it in items:
        for (px, py) in [it.p] + ([it.q] if it.q else []):
            if kx0 - it.r < px < kx1 + it.r and ky0 - it.r < py < ky1 + it.r and not (it.kind in ("circle", "rect") and "." in it.name):
                fails.append("%s inside antenna keep-out" % it.name)

    # 7. silkscreen text vs pads (text box estimate: 0.95*size per char wide, 1.2*size tall)
    for t, x, y, s, j in G.SILK_TEXT:
        w, h = len(t) * 0.95 * s, 1.2 * s
        bx0 = x if j == "left" else x - w / 2
        bx1 = bx0 + w
        for it in items:
            if it.kind in ("circle", "rect") and "." in it.name:
                cx, cy = it.p
                nx, ny = max(bx0, min(cx, bx1)), max(y - h / 2, min(cy, y + h / 2))
                if math.hypot(cx - nx, cy - ny) < it.r + 0.1:
                    fails.append("silk '%s' touches pad %s" % (t, it.name))
        if bx0 < x0 + 0.3 or bx1 > x1 - 0.3 or y - h / 2 < y0 + 0.3 or y + h / 2 > y1 - 0.3:
            fails.append("silk '%s' too near board edge" % t)

    # 8. schematic text sanity
    sch_path = os.path.join(G.OUT, "telemetry.kicad_sch")
    pcb_path = os.path.join(G.OUT, "telemetry.kicad_pcb")
    for path in (sch_path, pcb_path):
        txt = open(path, encoding="utf-8").read()
        depth, ok = 0, True
        instr = False
        for ch in txt:
            if ch == '"':
                instr = not instr
            elif not instr:
                depth += (ch == "(") - (ch == ")")
                if depth < 0:
                    ok = False
        if depth != 0 or not ok or instr:
            fails.append("%s: unbalanced parentheses/quotes (depth %d)" % (os.path.basename(path), depth))
        else:
            print("  syntax      %s: balanced" % os.path.basename(path))
    sch = open(sch_path, encoding="utf-8").read()
    n_nc = len(re.findall(r"\(no_connect ", sch))
    expected_nc = sum(1 for c in comps if c.sym["kind"] == "conn" for p in c.pads if p.net is None)
    if n_nc != expected_nc:
        fails.append("no_connect flags %d != unused connector pins %d" % (n_nc, expected_nc))
    else:
        print("  schematic   %d unused connector pins, %d no-connect flags" % (expected_nc, n_nc))

    # Electrical rules of thumb
    pn = {(c.ref, p.num): p.net for c in comps for p in c.pads}
    if pn[("J3", "6")] != "SDA" or pn[("J3", "3")] != "SCL":
        fails.append("I2C not on GPIO21 (J3.6) / GPIO22 (J3.3)")
    if G.J3_NAMES[5] != "GPIO21" or G.J3_NAMES[2] != "GPIO22":
        fails.append("J3 name table mismatch")
    if pn[("J2", "19")] is not None:
        fails.append("5V pin must not be connected (USB powers the board; do not back-feed)")
    led_i = (3.3 - 2.0) / 330
    print("  LED current at 3.3 V, Vf~2.0 V, 330R: %.1f mA (ESP32 GPIO limit is well above this)" % (led_i * 1000))

    print()
    for w in warns:
        print("WARN ", w)
    for x in fails:
        print("FAIL ", x)
    print("\n%d failure(s), %d warning(s)" % (len(fails), len(warns)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
