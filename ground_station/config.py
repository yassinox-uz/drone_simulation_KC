"""config.py - every setting and colour lives here.

Why a separate file?
    If you want to change the look of the app (or a number like the update speed)
    you only edit this one file. No other module contains "magic numbers".
"""

# ---- Window ---------------------------------------------------------------
APP_TITLE = "Drone Ground Control Station  -  SIMULATION"
WINDOW_SIZE = "1100x700"
WINDOW_MIN_SIZE = (900, 600)

# ---- Colours (dark theme). Format: "#RRGGBB" ------------------------------
BG = "#12161c"          # window background
PANEL = "#1b212a"       # card / panel background
PANEL_BORDER = "#2a323f"
TEXT = "#e6e9ee"        # main text
TEXT_DIM = "#8a94a3"    # secondary text
ACCENT = "#3d8bfd"      # blue accent

GREEN = "#2ecc71"       # connected / ok
AMBER = "#f5a623"       # connecting / warning
RED = "#e74c3c"         # disconnected / danger

# ---- Fonts: (family, size, style) ----------------------------------------
FONT_TITLE = ("Segoe UI", 16, "bold")
FONT_HEADING = ("Segoe UI", 11, "bold")
FONT_BODY = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)

# ---- Simulation timing ----------------------------------------------------
SENSOR_PERIOD_MS = 100      # sensors will be refreshed every 100 ms (used from stage 4)
CONNECT_DELAY_MS = 1500     # how long the fake "connecting..." phase lasts
