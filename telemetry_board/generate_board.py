#!/usr/bin/env python3
"""
Generates the KiCad project for the educational drone telemetry board.

    python generate_board.py          -> writes ./kicad/telemetry.{kicad_pro,kicad_sch,kicad_pcb} and ./bom.csv

Everything (schematic, PCB, BOM, checks) is derived from the single data model in this file,
so the three outputs cannot disagree about which pin is on which net.

Units: millimetres. PCB Y axis points DOWN (KiCad convention). Rotation: KiCad "angle" (CCW on screen).
"""
import csv
import json
import math
import os
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "kicad")
NS = uuid.UUID("6f1c3a52-0c1e-4b64-9d11-2f5a7b0c9e00")


def U(key):
    """Deterministic UUID so re-running the generator gives identical files."""
    return str(uuid.uuid5(NS, key))


# --------------------------------------------------------------------------------------
# 1. VERIFIED MODULE DATA
# --------------------------------------------------------------------------------------
# ESP32-DevKitC V4, header tables from Espressif's user guide (esp-dev-kits, ESP32-DevKitC).
# Position numbers run from the antenna end (1) to the USB end (19): the guide says the flash
# pins D0-D3/CMD/CLK (positions 16-19 of J2 and 17-19 of J3) sit "near the USB connector".
J2_NAMES = ["3V3", "EN", "GPIO36(VP)", "GPIO39(VN)", "GPIO34", "GPIO35", "GPIO32", "GPIO33",
            "GPIO25", "GPIO26", "GPIO27", "GPIO14", "GPIO12", "GND", "GPIO13", "GPIO9(D2)",
            "GPIO10(D3)", "GPIO11(CMD)", "5V"]
J3_NAMES = ["GND", "GPIO23", "GPIO22", "GPIO1(TX)", "GPIO3(RX)", "GPIO21", "GND", "GPIO19",
            "GPIO18", "GPIO5", "GPIO17", "GPIO16", "GPIO4", "GPIO0(BOOT)", "GPIO2", "GPIO15",
            "GPIO8(D1)", "GPIO7(D0)", "GPIO6(CLK)"]
# Row-to-row spacing: 25.40 mm, read from Espressif's esp32_devkitc_v4_dimensions.pdf
# (the drawing's dimension labels are 48.26, 27.94, 25.40, 2.54, ... ; 27.94 = 25.40 + 2.54).
ROW_SPACING = 25.40
PITCH = 2.54

# Hobby breakout modules. These vary by vendor, so the order below is the most common one
# and MUST be checked against the silkscreen of the module you actually buy.
MPU_NAMES = ["VCC", "GND", "SCL", "SDA", "XDA", "XCL", "AD0", "INT"]   # GY-521 style
BMP_NAMES = ["VCC", "GND", "SCL", "SDA", "CSB", "SDO"]                  # GY-BMP280 style
I2C_NAMES = ["3V3", "GND", "SCL", "SDA"]

NETS = ["+3V3", "GND", "SCL", "SDA", "MPU_INT", "LED_CTRL", "LED_A"]
NET_ID = {n: i + 1 for i, n in enumerate(NETS)}
# KiCad names nets from local labels with the sheet path prefix ("/SDA"); power symbols stay global.
AUTO_ID = {}
NET_NAME = {n: (n if n in ("+3V3", "GND") else "/" + n) for n in NETS}

# --------------------------------------------------------------------------------------
# 2. COMPONENT MODEL
# --------------------------------------------------------------------------------------
FP_SOCKET = "Connector_PinSocket_2.54mm:PinSocket_1x{n:02d}_P2.54mm_Vertical"
FP_RES = "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
FP_LED = "LED_THT:LED_D3.0mm"
FP_CDISC = "Capacitor_THT:C_Disc_D3.0mm_W2.0mm_P2.50mm"
FP_CPOL = "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm"
FP_HOLE = "MountingHole:MountingHole_3.2mm_M3"


class Pad:
    def __init__(self, num, dx, dy, shape, size, drill, net=None):
        self.num, self.dx, self.dy = str(num), dx, dy
        self.shape, self.size, self.drill, self.net = shape, size, drill, net
        self.x = self.y = None  # absolute, filled by Comp.place()


class Comp:
    def __init__(self, ref, value, fp, x, y, rot, pads, nets, sym, ref_at=None, in_bom=True,
                 on_sch=True, descr=""):
        self.ref, self.value, self.fp, self.x, self.y, self.rot = ref, value, fp, x, y, rot
        self.pads, self.sym, self.in_bom, self.on_sch, self.descr = pads, sym, in_bom, on_sch, descr
        self.ref_at = ref_at or (x, y - 2.5)
        self.uuid = U("sym-" + ref)
        for p in pads:
            p.net = nets.get(p.num)
            c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            p.x = round(x + p.dx * c + p.dy * s, 4)      # KiCad rotation convention (Y down)
            p.y = round(y - p.dx * s + p.dy * c, 4)
        self.n_pads = len(pads)


def socket(ref, names, x, y, nets, value, descr, ref_at):
    pads = [Pad(i + 1, 0, round(i * PITCH, 4), "rect" if i == 0 else "circle", 1.7, 1.0)
            for i in range(len(names))]
    c = Comp(ref, value, FP_SOCKET.format(n=len(names)), x, y, 0, pads, nets,
             dict(kind="conn", names=names), ref_at, descr=descr)
    for p, nm in zip(c.pads, names):   # KiCad auto-names the net of an unused (no-connect) pin
        p.autonet = None if p.net else "unconnected-(%s-%s-Pad%s)" % (ref, nm, p.num)
    return c


def build():
    comps = []
    esp_x, esp_y = 20.0, 20.0
    comps.append(socket("J2", J2_NAMES, esp_x, esp_y, {"1": "+3V3", "14": "GND"},
                        "ESP32-DevKitC V4 J2", "1x19 female socket, DevKit header J2", (esp_x, 17.6)))
    comps.append(socket("J3", J3_NAMES, esp_x + ROW_SPACING, esp_y,
                        {"1": "GND", "7": "GND", "3": "SCL", "6": "SDA", "8": "MPU_INT", "13": "LED_CTRL"},
                        "ESP32-DevKitC V4 J3", "1x19 female socket, DevKit header J3", (esp_x + ROW_SPACING, 17.6)))
    comps.append(socket("J4", MPU_NAMES, 60.0, 20.0,
                        {"1": "+3V3", "2": "GND", "3": "SCL", "4": "SDA", "7": "GND", "8": "MPU_INT"},
                        "MPU6050 (GY-521)", "1x08 female socket for MPU6050 breakout", (60.0, 17.6)))
    comps.append(socket("J5", BMP_NAMES, 70.0, 20.0,
                        {"1": "+3V3", "2": "GND", "3": "SCL", "4": "SDA", "5": "+3V3", "6": "GND"},
                        "BMP280 (GY-BMP280)", "1x06 female socket for BMP280 breakout", (70.0, 17.6)))
    comps.append(socket("J6", I2C_NAMES, 79.0, 20.0,
                        {"1": "+3V3", "2": "GND", "3": "SCL", "4": "SDA"},
                        "I2C_OUT", "1x04 pin socket: external I2C expansion", (79.0, 17.6)))

    def two(ref, value, fp, x, y, rot, p1, p2, shape1, size, drill, pitch, nets, sym, ref_at):
        pads = [Pad(1, 0, 0, shape1, size, drill), Pad(2, pitch, 0, "circle", size, drill)]
        return Comp(ref, value, fp, x, y, rot, pads, nets, sym, ref_at)

    # Pull-ups: rot 270 puts pad 2 straight BELOW pad 1 (KiCad: x'=x cos+y sin, y'=-x sin+y cos).
    comps.append(two("R2", "4.7k", FP_RES, 53.0, 17.46, 270, 0, 0, "rect", 1.6, 0.8, 7.62,
                     {"1": "+3V3", "2": "SCL"}, dict(kind="r"), (51.0, 15.9)))
    comps.append(two("R3", "4.7k", FP_RES, 55.5, 20.0, 270, 0, 0, "rect", 1.6, 0.8, 7.62,
                     {"1": "+3V3", "2": "SDA"}, dict(kind="r"), (57.0, 23.8)))
    comps.append(two("R1", "330R", FP_RES, 50.0, 50.48, 0, 0, 0, "rect", 1.6, 0.8, 7.62,
                     {"1": "LED_CTRL", "2": "LED_A"}, dict(kind="r"), (53.8, 48.3)))
    # LED: pad1 = cathode (K), pad2 = anode (A). rot 180 puts the anode on the LEFT (towards R1).
    comps.append(two("D1", "LED_RED", FP_LED, 65.0, 50.48, 180, 0, 0, "rect", 1.8, 0.9, 2.54,
                     {"1": "GND", "2": "LED_A"}, dict(kind="led"), (63.7, 47.6)))
    # Decoupling: C2 100 nF disc, C1 10 uF electrolytic (pad 1 = +).
    comps.append(two("C2", "100nF", FP_CDISC, 64.0, 20.0, 270, 0, 0, "rect", 1.6, 0.8, 2.5,
                     {"1": "+3V3", "2": "GND"}, dict(kind="c"), (64.0, 24.2)))
    comps.append(two("C1", "10uF", FP_CPOL, 67.0, 20.0, 270, 0, 0, "rect", 1.6, 0.8, 2.0,
                     {"1": "+3V3", "2": "GND"}, dict(kind="cp"), (67.0, 24.2)))
    # Mounting holes: PCB-only parts (no schematic symbol).
    for i, (hx, hy) in enumerate([(13, 17), (85, 17), (13, 67), (85, 67)], 1):
        comps.append(Comp("H%d" % i, "MountingHole_3.2mm", FP_HOLE, hx, hy, 0,
                          [Pad("", 0, 0, "npth", 3.2, 3.2)], {}, dict(kind="hole"), (hx, hy + 3.4 if hy < 40 else hy - 3.4),
                          in_bom=False, on_sch=False))
    return comps


# Board outline and copper
OUTLINE = (10.0, 14.0, 88.0, 70.0)           # x0, y0, x1, y1
KEEPOUT = (15.0, 14.0, 51.0, 19.0)           # antenna keep-out (copper) above ESP32 module pin-1 end
TRACK_SIG, TRACK_PWR = 0.25, 0.30
VIA_DIA, VIA_DRILL = 0.8, 0.4

#                net      width       layer   points
TRACKS = [
    ("+3V3",     TRACK_PWR, "F.Cu", [(20, 20), (23, 20), (23, 21.27), (52, 21.27), (52, 20), (79, 20)]),
    ("+3V3",     TRACK_PWR, "F.Cu", [(53, 17.46), (53, 20)]),
    ("SCL",      TRACK_SIG, "F.Cu", [(45.4, 25.08), (79, 25.08)]),
    ("SDA",      TRACK_SIG, "F.Cu", [(45.4, 32.7), (50, 32.7), (50, 27.62), (79, 27.62)]),
    ("MPU_INT",  TRACK_SIG, "F.Cu", [(45.4, 37.78), (60, 37.78)]),
    ("LED_CTRL", TRACK_SIG, "F.Cu", [(45.4, 50.48), (50, 50.48)]),
    ("LED_A",    TRACK_SIG, "F.Cu", [(57.62, 50.48), (62.46, 50.48)]),
    # BMP280 CSB -> 3V3, jumping under the SCL/SDA lines on the bottom layer
    ("+3V3",     TRACK_PWR, "F.Cu", [(70, 30.16), (74, 30.16)]),
    ("+3V3",     TRACK_PWR, "B.Cu", [(74, 30.16), (74, 20)]),
]
VIAS = [("+3V3", (74, 30.16)), ("+3V3", (74, 20))]

SILK_TEXT = [  # (text, x, y, size, justify)
    ("3V3", 21.6, 20.0, 1.0, "left"), ("GND", 21.6, 52.02, 1.0, "left"),
    ("SCL", 47.6, 25.08, 1.0, "left"), ("SDA", 47.6, 32.7, 1.0, "left"),
    ("INT", 47.6, 37.78, 1.0, "left"), ("LED", 47.6, 48.4, 1.0, "left"),
    ("MPU6050 0x68", 60.0, 40.6, 1.0, "center"), ("BMP280 0x76", 70.0, 36.2, 1.0, "center"),
    ("I2C OUT", 79.0, 31.4, 1.0, "center"),
    ("3V3", 81.4, 20.0, 1.0, "left"), ("GND", 81.4, 22.54, 1.0, "left"),
    ("SCL", 81.4, 25.08, 1.0, "left"), ("SDA", 81.4, 27.62, 1.0, "left"),
    ("TELEMETRY BOARD v1", 60.0, 62.0, 1.2, "center"),
    ("USB end", 32.7, 68.2, 1.0, "center"), ("antenna end", 32.7, 15.8, 1.0, "center"),
]


# --------------------------------------------------------------------------------------
# 3. S-EXPRESSION HELPERS
# --------------------------------------------------------------------------------------
def f(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def eff(size=1.27, hide=False, justify=None, thick=None):
    t = "(font (size %s %s)%s)" % (f(size), f(size), (" (thickness %s)" % f(thick)) if thick else "")
    return "(effects %s%s%s)" % (t, (" (justify %s)" % justify) if justify else "", " (hide yes)" if hide else "")


def prop(name, val, x, y, ang=0, hide=False, size=1.27, layer=None, justify=None, key=None):
    ly = (' (layer "%s")' % layer) if layer else ""
    uu = (' (uuid "%s")' % U(key)) if (layer and key) else ""
    return '(property "%s" "%s" (at %s %s %s)%s%s %s)' % (name, val, f(x), f(y), f(ang), ly, uu,
                                                           eff(size, hide, justify, 0.15 if layer else None))


# --------------------------------------------------------------------------------------
# 4. SCHEMATIC
# --------------------------------------------------------------------------------------
SCH_ROOT = U("sch-root")
ST = "(stroke (width 0) (type default))"
ST2 = "(stroke (width 0.254) (type default))"


def lib_conn(name, pin_names, fp):
    n = len(pin_names)
    top = (n - 1) / 2 * PITCH
    w = 17.78
    pins = ""
    for i, pn in enumerate(pin_names):
        pins += ('(pin passive line (at -5.08 %s 0) (length 5.08) (name "%s" %s) (number "%d" %s))\n'
                 % (f(top - i * PITCH), pn, eff(), i + 1, eff()))
    return ('(symbol "Telemetry:%s" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
            '%s\n%s\n%s\n%s\n%s\n'
            '(symbol "%s_0_1" (rectangle (start 0 %s) (end %s %s) %s (fill (type background))))\n'
            '(symbol "%s_1_1"\n%s))' % (
                name, prop("Reference", "J", 0, top + 3.81), prop("Value", name, 0, -top - 3.81),
                prop("Footprint", fp, 0, 0, hide=True), prop("Datasheet", "", 0, 0, hide=True),
                prop("Description", "Generated connector symbol", 0, 0, hide=True),
                name, f(top + 1.27), f(w), f(-top - 1.27), ST2, name, pins))


def lib_two_pin(libid, short, ref, body, pin1, pin2, fp=""):
    nm1, nm2 = pin1, pin2
    return ('(symbol "%s" (pin_names (offset 0)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
            '%s\n%s\n%s\n%s\n%s\n'
            '(symbol "%s_0_1" %s)\n'
            '(symbol "%s_1_1"\n'
            '(pin passive line (at 0 3.81 270) (length 1.27) (name "%s" %s) (number "%s" %s))\n'
            '(pin passive line (at 0 -3.81 90) (length 1.27) (name "%s" %s) (number "%s" %s))))' % (
                libid, prop("Reference", ref, 2.032, 0, justify="left"), prop("Value", short, 2.032, -2.54, justify="left"),
                prop("Footprint", fp, 0, 0, hide=True), prop("Datasheet", "~", 0, 0, hide=True),
                prop("Description", short, 0, 0, hide=True), short, body,
                short, nm1[1], eff(), nm1[0], eff(), nm2[1], eff(), nm2[0], eff()))


def lib_power(libid, short, graphics, pin_angle, ptype="power_in", flag=False):
    return ('(symbol "%s" (power) (pin_names (offset 0)) (exclude_from_sim no) (in_bom no) (on_board no)\n'
            '%s\n%s\n%s\n%s\n%s\n'
            '(symbol "%s_0_1" %s)\n'
            '(symbol "%s_1_1" (pin %s line (at 0 0 %d) (length 0) hide (name "%s" %s) (number "1" %s))))' % (
                libid, prop("Reference", "#FLG" if flag else "#PWR", 0, -6.35 if not flag else 0, hide=True),
                prop("Value", short, 0, -3.81 if short == "GND" else 3.81),
                prop("Footprint", "", 0, 0, hide=True), prop("Datasheet", "", 0, 0, hide=True),
                prop("Description", "Power symbol", 0, 0, hide=True), short, graphics, short,
                ptype, pin_angle, short, eff(), eff()))


def lib_symbols():
    out = []
    out.append(lib_conn("ESP32_DevKitC_V4_J2", J2_NAMES, FP_SOCKET.format(n=19)))
    out.append(lib_conn("ESP32_DevKitC_V4_J3", J3_NAMES, FP_SOCKET.format(n=19)))
    out.append(lib_conn("MPU6050_GY521", MPU_NAMES, FP_SOCKET.format(n=8)))
    out.append(lib_conn("BMP280_GYBMP280", BMP_NAMES, FP_SOCKET.format(n=6)))
    out.append(lib_conn("I2C_OUT", I2C_NAMES, FP_SOCKET.format(n=4)))
    out.append(lib_two_pin("Device:R", "R", "R",
                           '(rectangle (start -1.016 -2.54) (end 1.016 2.54) %s (fill (type none)))' % ST2,
                           ("1", "~"), ("2", "~")))
    plates = ('(polyline (pts (xy -2.032 -0.762) (xy 2.032 -0.762)) %s (fill (type none)))'
              '(polyline (pts (xy -2.032 0.762) (xy 2.032 0.762)) %s (fill (type none)))' % (ST2, ST2))
    out.append(lib_two_pin("Device:C", "C", "C", plates, ("1", "~"), ("2", "~")))
    out.append(lib_two_pin("Device:C_Polarized", "C_Polarized", "C", plates +
                           '(polyline (pts (xy -1.5 1.8) (xy -0.5 1.8)) %s (fill (type none)))'
                           '(polyline (pts (xy -1.0 1.3) (xy -1.0 2.3)) %s (fill (type none)))' % (ST, ST),
                           ("1", "+"), ("2", "-")))
    led = ('(polyline (pts (xy -1.27 1.27) (xy 1.27 1.27) (xy 0 -1.27) (xy -1.27 1.27)) %s (fill (type none)))'
           '(polyline (pts (xy -1.27 -1.27) (xy 1.27 -1.27)) %s (fill (type none)))' % (ST2, ST2))
    # NOTE: custom vertical LED symbol. Pin 1 = K (bottom), pin 2 = A (top) to match LED_THT footprints.
    out.append(('(symbol "Telemetry:LED_V" (pin_names (offset 0)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
                '%s\n%s\n%s\n%s\n%s\n(symbol "LED_V_0_1" %s)\n'
                '(symbol "LED_V_1_1"\n'
                '(pin passive line (at 0 -3.81 90) (length 2.54) (name "K" %s) (number "1" %s))\n'
                '(pin passive line (at 0 3.81 270) (length 2.54) (name "A" %s) (number "2" %s))))') % (
        prop("Reference", "D", 2.032, 0, justify="left"), prop("Value", "LED", 2.032, -2.54, justify="left"),
        prop("Footprint", "", 0, 0, hide=True), prop("Datasheet", "~", 0, 0, hide=True),
        prop("Description", "LED, cathode = pin 1", 0, 0, hide=True), led, eff(), eff(), eff(), eff()))
    out.append(lib_power("power:GND", "GND",
                         '(polyline (pts (xy 0 0) (xy 0 -1.27) (xy 1.27 -1.27) (xy 0 -2.54) (xy -1.27 -1.27) (xy 0 -1.27)) %s (fill (type none)))' % ST,
                         270))
    out.append(lib_power("power:+3V3", "+3V3",
                         '(polyline (pts (xy -0.762 1.27) (xy 0 2.54)) %s (fill (type none)))'
                         '(polyline (pts (xy 0 0) (xy 0 2.54)) %s (fill (type none)))'
                         '(polyline (pts (xy 0 2.54) (xy 0.762 1.27)) %s (fill (type none)))' % (ST, ST, ST), 90))
    out.append(lib_power("power:PWR_FLAG", "PWR_FLAG",
                         '(polyline (pts (xy 0 0) (xy 0 1.27) (xy -1.016 1.905) (xy 0 2.54) (xy 1.016 1.905) (xy 0 1.27)) %s (fill (type none)))' % ST,
                         90, ptype="power_out", flag=True))
    return "\n".join(out)


SCH_PLACE = {  # symbol origin on the sheet (mm, on the 1.27 grid)
    "J2": (63.5, 101.6), "J3": (146.05, 101.6), "J4": (241.3, 63.5), "J5": (241.3, 127.0),
    "J6": (241.3, 177.8), "R2": (190.5, 152.4), "R3": (203.2, 152.4), "C2": (215.9, 152.4),
    "C1": (228.6, 152.4), "R1": (101.6, 190.5), "D1": (101.6, 203.2),
}
LIBID = {"J2": "Telemetry:ESP32_DevKitC_V4_J2", "J3": "Telemetry:ESP32_DevKitC_V4_J3",
         "J4": "Telemetry:MPU6050_GY521", "J5": "Telemetry:BMP280_GYBMP280", "J6": "Telemetry:I2C_OUT",
         "R1": "Device:R", "R2": "Device:R", "R3": "Device:R", "C2": "Device:C", "C1": "Device:C_Polarized",
         "D1": "Telemetry:LED_V"}


def build_schematic(comps):
    parts = []
    wires, labels, ncs, pwrs = [], [], [], []
    cnt = {"pwr": 0, "flg": 0}

    def wire(a, b):
        wires.append('(wire (pts (xy %s %s) (xy %s %s)) %s (uuid "%s"))' % (
            f(a[0]), f(a[1]), f(b[0]), f(b[1]), ST, U("w%d" % len(wires) + str(a) + str(b))))

    def label(name, pt, ang, just):
        labels.append('(label "%s" (at %s %s %d) %s (uuid "%s"))' % (
            name, f(pt[0]), f(pt[1]), ang, eff(1.27, justify=just + " bottom"), U("l%d" % len(labels) + name + str(pt))))

    def power(net, pt, rot):
        cnt["pwr"] += 1
        sym = "power:GND" if net == "GND" else "power:+3V3"
        pwrs.append(
            '(symbol (lib_id "%s") (at %s %s %d) (unit 1) (exclude_from_sim no) (in_bom no) (on_board no) (dnp no) (uuid "%s")\n'
            '%s\n%s\n(pin "1" (uuid "%s"))\n(instances (project "telemetry" (path "/%s" (reference "#PWR%02d") (unit 1)))))' % (
                sym, f(pt[0]), f(pt[1]), rot, U("pwr%d" % cnt["pwr"]),
                prop("Reference", "#PWR%02d" % cnt["pwr"], pt[0], pt[1], hide=True),
                prop("Value", net, pt[0] - 4.5, pt[1] - 0.5 if net != "GND" else pt[1] + 2.0, 0, justify="right"),
                U("pwrpin%d" % cnt["pwr"]), SCH_ROOT, cnt["pwr"]))

    def flag(pt):
        cnt["flg"] += 1
        pwrs.append(
            '(symbol (lib_id "power:PWR_FLAG") (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom no) (on_board no) (dnp no) (uuid "%s")\n'
            '%s\n%s\n(pin "1" (uuid "%s"))\n(instances (project "telemetry" (path "/%s" (reference "#FLG%02d") (unit 1)))))' % (
                f(pt[0]), f(pt[1]), U("flg%d" % cnt["flg"]), prop("Reference", "#FLG%02d" % cnt["flg"], pt[0], pt[1], hide=True),
                prop("Value", "PWR_FLAG", pt[0], pt[1] - 3, hide=True), U("flgpin%d" % cnt["flg"]), SCH_ROOT, cnt["flg"]))

    def connect(pt, net, away):
        """Attach a net to a pin end. away = unit direction (dx,dy) the stub leaves in."""
        if net in ("GND", "+3V3"):
            rot = {"GND": {(-1, 0): 90, (0, 1): 0, (0, -1): 180}, "+3V3": {(-1, 0): 90, (0, 1): 180, (0, -1): 0}}[net][away]
            power(net, pt, rot)
        else:
            label(net, pt, 180 if away == (-1, 0) else (270 if away == (0, 1) else 90),
                  "right" if away == (-1, 0) else "left")

    for c in comps:
        if not c.on_sch:
            continue
        X, Y = SCH_PLACE[c.ref]
        k = c.sym["kind"]
        propsx = [prop("Reference", c.ref, X, Y - (c.n_pads / 2) * PITCH - 3.0 if k == "conn" else Y, justify=None if k == "conn" else "left"),
                  prop("Value", c.value, X, Y + (c.n_pads / 2) * PITCH + 3.0 if k == "conn" else Y + 2.54, justify=None if k == "conn" else "left"),
                  prop("Footprint", c.fp, X, Y, hide=True), prop("Datasheet", "", X, Y, hide=True)]
        pins = "".join('(pin "%s" (uuid "%s"))\n' % (p.num, U("pin-%s-%s" % (c.ref, p.num))) for p in c.pads)
        parts.append('(symbol (lib_id "%s") (at %s %s 0) (unit 1) (exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no) (uuid "%s")\n%s\n%s'
                     '(instances (project "telemetry" (path "/%s" (reference "%s") (unit 1)))))' % (
                         LIBID[c.ref], f(X), f(Y), c.uuid, "\n".join(propsx), pins, SCH_ROOT, c.ref))
        if k == "conn":
            n = c.n_pads
            top = (n - 1) / 2 * PITCH
            for i, p in enumerate(c.pads):
                pt = (round(X - 5.08, 4), round(Y - top + i * PITCH, 4))
                if p.net is None:
                    ncs.append('(no_connect (at %s %s) (uuid "%s"))' % (f(pt[0]), f(pt[1]), U("nc-%s-%s" % (c.ref, p.num))))
                else:
                    end = (round(pt[0] - 5.08, 4), pt[1])
                    wire(pt, end)
                    connect(end, p.net, (-1, 0))
                    if c.ref == "J6" and p.num in ("1", "2"):
                        flag(end)
        else:
            # vertical 2-pin parts: pin 1 at top (R, C, C+) except LED_V where pin 2 (anode) is top
            top_pt, bot_pt = (X, round(Y - 3.81, 4)), (X, round(Y + 3.81, 4))
            pn = {p.num: p for p in c.pads}
            if k == "led":
                top_net, bot_net = pn["2"].net, pn["1"].net
            else:
                top_net, bot_net = pn["1"].net, pn["2"].net
            for pt, net, away in ((top_pt, top_net, (0, -1)), (bot_pt, bot_net, (0, 1))):
                end = (pt[0], round(pt[1] + away[1] * 2.54, 4))
                wire(pt, end)
                connect(end, net, away)

    body = "\n".join(parts + pwrs + wires + labels + ncs)
    text = ('(kicad_sch (version 20231120) (generator "eeschema") (generator_version "8.0")\n'
            '(uuid "%s")\n(paper "A3")\n'
            '(title_block (title "Educational Drone Telemetry Board") (rev "1") '
            '(comment 1 "ESP32-DevKitC V4 + MPU6050 + BMP280 on I2C (GPIO21=SDA, GPIO22=SCL)"))\n'
            '(lib_symbols\n%s)\n%s\n(sheet_instances (path "/" (page "1"))))\n' % (SCH_ROOT, lib_symbols(), body))
    return text


# --------------------------------------------------------------------------------------
# 5. PCB
# --------------------------------------------------------------------------------------
def local_xy(c, ax, ay):
    """absolute point -> footprint-local coordinates (inverse of the rotation above)."""
    dx, dy = ax - c.x, ay - c.y
    cs, sn = math.cos(math.radians(c.rot)), math.sin(math.radians(c.rot))
    return round(dx * cs - dy * sn, 4), round(dx * sn + dy * cs, 4)


def fp_lines(c):
    """silkscreen + courtyard in local coords."""
    L = []
    def line(a, b, layer, w):
        L.append('(fp_line (start %s %s) (end %s %s) (stroke (width %s) (type default)) (layer "%s") (uuid "%s"))' % (
            f(a[0]), f(a[1]), f(b[0]), f(b[1]), f(w), layer, U("fl%s%d" % (c.ref, len(L)))))
    def rect(x0, y0, x1, y1, layer, w):
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            line(pts[i], pts[(i + 1) % 4], layer, w)
    k = c.sym["kind"]
    if k == "conn":
        n = c.n_pads
        rect(-1.27, -1.27, 1.27, (n - 1) * PITCH + 1.27, "F.SilkS", 0.12)
        rect(-1.77, -1.77, 1.77, (n - 1) * PITCH + 1.77, "F.CrtYd", 0.05)
    elif k == "hole":
        pass
    else:
        pitch = c.pads[1].dx
        m = c.pads[0].size / 2 + 0.2
        rect(-m, -m, pitch + m, m, "F.CrtYd", 0.05)
        if k == "r":
            line((1.1, 0), (pitch - 1.1, 0), "F.SilkS", 0.12)
        elif k == "led":
            line((-0.0, -1.7), (pitch, -1.7), "F.SilkS", 0.12)
    return "\n".join(L)


def pcb_footprint(c):
    pads = []
    for p in c.pads:
        net = (' (net %d "%s")' % (NET_ID[p.net], NET_NAME[p.net])) if p.net else ""
        if not p.net and getattr(p, "autonet", None):
            net = ' (net %d "%s")' % (AUTO_ID[p.autonet], p.autonet)
        ang = (" %s" % f(c.rot)) if c.rot else ""
        if p.shape == "npth":
            pads.append('(pad "" np_thru_hole circle (at %s %s%s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask") (uuid "%s"))' % (
                f(p.dx), f(p.dy), ang, f(p.size), f(p.size), f(p.drill), U("pad-%s-npth" % c.ref)))
        else:
            pads.append('(pad "%s" thru_hole %s (at %s %s%s) (size %s %s) (drill %s) (layers "*.Cu" "*.Mask") (remove_unused_layers no)%s (uuid "%s"))' % (
                p.num, p.shape, f(p.dx), f(p.dy), ang, f(p.size), f(p.size), f(p.drill), net, U("pad-%s-%s" % (c.ref, p.num))))
    rx, ry = local_xy(c, *c.ref_at)
    rot_attr = (" %s" % f(c.rot)) if c.rot else ""
    return ('(footprint "%s" (layer "F.Cu") (uuid "%s") (at %s %s%s)\n'
            '%s\n%s\n%s\n%s\n'
            '%s\n(attr through_hole)\n%s\n%s\n)' % (
                c.fp, U("fp-" + c.ref), f(c.x), f(c.y), rot_attr,
                prop("Reference", c.ref, rx, ry, c.rot and -c.rot or 0, layer="F.SilkS", size=1.0, key="ref-" + c.ref),
                prop("Value", c.value, 0, 0, 0, hide=True, layer="F.Fab", size=1.0, key="val-" + c.ref),
                prop("Footprint", c.fp, 0, 0, 0, hide=True, layer="F.Fab", size=1.27, key="fpp-" + c.ref),
                prop("Datasheet", "", 0, 0, 0, hide=True, layer="F.Fab", size=1.27, key="ds-" + c.ref),
                ('(path "/%s")' % c.uuid) if c.on_sch else "", fp_lines(c), "\n".join(pads)))


def build_pcb(comps):
    out = []
    out.append('(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0")\n'
               '(general (thickness 1.6) (legacy_teardrops no))\n(paper "A4")\n'
               '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (32 "B.Adhes" user "B.Adhesive") (33 "F.Adhes" user "F.Adhesive") '
               '(34 "B.Paste" user) (35 "F.Paste" user) (36 "B.SilkS" user "B.Silkscreen") (37 "F.SilkS" user "F.Silkscreen") '
               '(38 "B.Mask" user) (39 "F.Mask" user) (40 "Dwgs.User" user "User.Drawings") (41 "Cmts.User" user "User.Comments") '
               '(42 "Eco1.User" user "User.Eco1") (43 "Eco2.User" user "User.Eco2") (44 "Edge.Cuts" user) (45 "Margin" user) '
               '(46 "B.CrtYd" user "B.Courtyard") (47 "F.CrtYd" user "F.Courtyard") (48 "B.Fab" user) (49 "F.Fab" user))\n'
               '(setup (pad_to_mask_clearance 0) (allow_soldermask_bridges_in_footprints no))')
    out.append('(net 0 "")')
    for n in NETS:
        out.append('(net %d "%s")' % (NET_ID[n], NET_NAME[n]))
    AUTO_ID.clear()
    for c in comps:
        for p in c.pads:
            if getattr(p, "autonet", None):
                AUTO_ID[p.autonet] = len(NETS) + 1 + len(AUTO_ID)
                out.append('(net %d "%s")' % (AUTO_ID[p.autonet], p.autonet))
    for c in comps:
        out.append(pcb_footprint(c))
    x0, y0, x1, y1 = OUTLINE
    out.append('(gr_rect (start %s %s) (end %s %s) (stroke (width 0.1) (type default)) (fill none) (layer "Edge.Cuts") (uuid "%s"))' % (
        f(x0), f(y0), f(x1), f(y1), U("outline")))
    for i, (t, x, y, s, j) in enumerate(SILK_TEXT):
        out.append('(gr_text "%s" (at %s %s) (layer "F.SilkS") (uuid "%s") (effects (font (size %s %s) (thickness 0.15))%s))' % (
            t, f(x), f(y), U("txt%d" % i), f(s), f(s), "" if j == "center" else " (justify %s)" % j))
    for ti, (net, w, layer, pts) in enumerate(TRACKS):
        for si in range(len(pts) - 1):
            a, b = pts[si], pts[si + 1]
            out.append('(segment (start %s %s) (end %s %s) (width %s) (layer "%s") (net %d) (uuid "%s"))' % (
                f(a[0]), f(a[1]), f(b[0]), f(b[1]), f(w), layer, NET_ID[net], U("seg%d-%d" % (ti, si))))
    for vi, (net, (x, y)) in enumerate(VIAS):
        out.append('(via (at %s %s) (size %s) (drill %s) (layers "F.Cu" "B.Cu") (net %d) (uuid "%s"))' % (
            f(x), f(y), f(VIA_DIA), f(VIA_DRILL), NET_ID[net], U("via%d" % vi)))
    m = 0.5
    out.append('(zone (net %d) (net_name "GND") (layer "B.Cu") (uuid "%s") (name "GND_pour") (hatch edge 0.5)\n'
               '(connect_pads (clearance 0.3)) (min_thickness 0.25) (filled_areas_thickness no)\n'
               '(fill yes (thermal_gap 0.5) (thermal_bridge_width 0.5))\n'
               '(polygon (pts (xy %s %s) (xy %s %s) (xy %s %s) (xy %s %s))))' % (
                   NET_ID["GND"], U("zone-gnd"), f(x0 + m), f(y0 + m), f(x1 - m), f(y0 + m), f(x1 - m), f(y1 - m), f(x0 + m), f(y1 - m)))
    kx0, ky0, kx1, ky1 = KEEPOUT
    out.append('(zone (net 0) (net_name "") (layers "F&B.Cu") (uuid "%s") (name "ESP32_antenna_keepout") (hatch edge 0.5)\n'
               '(connect_pads (clearance 0)) (min_thickness 0.25) (filled_areas_thickness no)\n'
               '(keepout (tracks not_allowed) (vias not_allowed) (pads allowed) (copperpour not_allowed) (footprints allowed))\n'
               '(fill (thermal_gap 0.5) (thermal_bridge_width 0.5))\n'
               '(polygon (pts (xy %s %s) (xy %s %s) (xy %s %s) (xy %s %s))))' % (
                   U("zone-keepout"), f(kx0), f(ky0), f(kx1), f(ky0), f(kx1), f(ky1), f(kx0), f(ky1)))
    out.append(")")
    return "\n".join(out) + "\n"


PRO = {
    "board": {"design_settings": {"rules": {"min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.6,
                                            "min_through_hole_diameter": 0.3, "min_copper_edge_clearance": 0.4}}},
    "meta": {"filename": "telemetry.kicad_pro", "version": 1},
    "net_settings": {"classes": [{"name": "Default", "clearance": 0.2, "track_width": 0.25,
                                  "via_diameter": 0.8, "via_drill": 0.4}], "meta": {"version": 3}},
    "sheets": [], "text_variables": {},
}


def bom(comps):
    groups = {}
    for c in comps:
        if not c.in_bom:
            continue
        groups.setdefault((c.value, c.fp), []).append(c)
    desc = {
        "ESP32-DevKitC V4 J2": "1x19 female header socket 2.54 mm (one of a pair, sockets for the ESP32 DevKit)",
        "ESP32-DevKitC V4 J3": "1x19 female header socket 2.54 mm (pair with J2)",
        "MPU6050 (GY-521)": "1x08 female header socket 2.54 mm for the MPU6050 breakout",
        "BMP280 (GY-BMP280)": "1x06 female header socket 2.54 mm for the BMP280 breakout",
        "I2C_OUT": "1x04 female header socket 2.54 mm, external I2C expansion",
        "4.7k": "Resistor 4.7 kOhm 1/4 W through-hole, I2C pull-up",
        "330R": "Resistor 330 Ohm 1/4 W through-hole, LED series resistor",
        "LED_RED": "LED 3 mm red through-hole",
        "100nF": "Ceramic disc capacitor 100 nF, 3.3 V rail decoupling, >=16 V",
        "10uF": "Electrolytic capacitor 10 uF radial 5 mm, >=10 V (observe polarity)",
    }
    rows = []
    for (value, fp), cs in groups.items():
        # J2/J3 are the same 1x19 part: merge for purchasing
        rows.append(["+".join(c.ref for c in cs), len(cs), value, fp.split(":")[1], desc.get(value, "")])
    merged = {}
    for r in rows:
        merged.setdefault((r[3], r[4].split("(")[0].strip() if "socket" in r[4] else r[4]), []).append(r)
    final = []
    for r in rows:
        final.append(r)
    # purchasing view: fold J2+J3
    j = [r for r in final if r[3].startswith("PinSocket_1x19")]
    others = [r for r in final if not r[3].startswith("PinSocket_1x19")]
    folded = [["J2,J3", 2, "1x19 socket", "PinSocket_1x19_P2.54mm_Vertical",
               "1x19 female header socket 2.54 mm, one per DevKit header row"]]
    final = folded + others
    extra = [
        ["(plug-in)", 1, "ESP32-DevKitC V4", "-", "ESP32 development board, 2x19 headers, micro-USB (NOT soldered to this PCB)"],
        ["(plug-in)", 1, "MPU6050 breakout", "-", "GY-521-style module, 8-pin header VCC GND SCL SDA XDA XCL AD0 INT (check your silkscreen)"],
        ["(plug-in)", 1, "BMP280 breakout", "-", "GY-BMP280-style module, 6-pin header VCC GND SCL SDA CSB SDO (check your silkscreen)"],
        ["H1-H4", 4, "M3 screw (optional)", "MountingHole_3.2mm_M3", "Mounting hardware, board only, not in schematic"],
    ]
    return final + extra


def main():
    os.makedirs(OUT, exist_ok=True)
    comps = build()
    with open(os.path.join(OUT, "telemetry.kicad_sch"), "w", newline="\n") as fh:
        fh.write(build_schematic(comps))
    with open(os.path.join(OUT, "telemetry.kicad_pcb"), "w", newline="\n") as fh:
        fh.write(build_pcb(comps))
    with open(os.path.join(OUT, "telemetry.kicad_pro"), "w", newline="\n") as fh:
        json.dump(PRO, fh, indent=2)
    with open(os.path.join(HERE, "bom.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Reference", "Qty", "Value", "Footprint", "Description"])
        w.writerows(bom(comps))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
