"""app_window.py - builds the main window and wires the modules together.

This is the "conductor". It creates the pieces (widgets, connection) and connects them.
In later stages the empty placeholder cards below get filled with real content.
"""

import tkinter as tk

import config
import connection
from flight_state_panel import FlightStatePanel
from widgets import Card, StatusIndicator

# Which colour goes with which connection state
STATE_COLOURS = {
    connection.DISCONNECTED: config.RED,
    connection.CONNECTING: config.AMBER,
    connection.CONNECTED: config.GREEN,
}


class GroundStationApp:
    def __init__(self, root):
        self.root = root
        root.title(config.APP_TITLE)
        root.geometry(config.WINDOW_SIZE)
        root.minsize(*config.WINDOW_MIN_SIZE)
        root.configure(bg=config.BG)

        self.link = connection.Connection(root, config.CONNECT_DELAY_MS, self.on_connection_changed)

        self._build_header()
        self._build_body()

    # ---- layout ----------------------------------------------------------
    def _build_header(self):
        header = tk.Frame(self.root, bg=config.BG)
        header.pack(fill="x", padx=16, pady=(14, 8))

        tk.Label(header, text="Ground Control Station", bg=config.BG, fg=config.TEXT,
                 font=config.FONT_TITLE).pack(side="left")

        # right side: button then indicator (pack side="right" fills from the right edge)
        self.connect_btn = tk.Button(
            header, text="Connect", command=self.link.toggle, bg=config.ACCENT, fg="white",
            activebackground=config.ACCENT, activeforeground="white", relief="flat",
            font=config.FONT_BODY, padx=14, pady=4, cursor="hand2")
        self.connect_btn.pack(side="right")

        self.status = StatusIndicator(header)
        self.status.pack(side="right", padx=16)

    def _build_body(self):
        body = tk.Frame(self.root, bg=config.BG)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        # grid: 2 columns, 2 rows; weight=1 means "grow when the window grows"
        for col in (0, 1):
            body.columnconfigure(col, weight=1)
        for row in (0, 1):
            body.rowconfigure(row, weight=1)

        # Placeholders. Each stage replaces one of these with the real thing.
        placeholders = [
            ("Flight view (stage 5)", 0, 0),
            ("Flight controls (stage 2)", 1, 0), ("Stick sliders (stage 3)", 1, 1),
        ]
        ai_card = Card(body, "AI flight state (MPU6050)")
        ai_card.grid(row=0, column=1, sticky="nsew", padx=6, pady=6)
        self.flight_state = FlightStatePanel(self.root, ai_card.body)

        for title, row, col in placeholders:
            card = Card(body, title)
            card.grid(row=row, column=col, sticky="nsew", padx=6, pady=6)
            tk.Label(card.body, text="coming soon", bg=config.PANEL, fg=config.TEXT_DIM,
                     font=config.FONT_BODY).pack(expand=True)

    # ---- reacting to events ---------------------------------------------
    def on_connection_changed(self, state):
        """Called by connection.py every time the link state changes."""
        self.status.show(state, STATE_COLOURS[state])
        self.connect_btn.config(text="Connect" if state == connection.DISCONNECTED else "Disconnect")
        if state == connection.CONNECTED:
            self.flight_state.start()
        else:
            self.flight_state.stop()
