"""widgets.py - small reusable pieces of user interface.

A "widget" is any visible Tkinter object (button, label, canvas...).
Here we build our own widgets out of standard ones so the main window stays tidy.
"""

import tkinter as tk

import config


class Card(tk.Frame):
    """A dark rounded-looking panel with a heading. Other widgets go inside self.body."""

    def __init__(self, parent, title):
        super().__init__(parent, bg=config.PANEL, highlightthickness=1,
                         highlightbackground=config.PANEL_BORDER)
        tk.Label(self, text=title.upper(), bg=config.PANEL, fg=config.TEXT_DIM,
                 font=config.FONT_SMALL, anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        self.body = tk.Frame(self, bg=config.PANEL)
        self.body.pack(fill="both", expand=True, padx=12, pady=(0, 12))


class StatusIndicator(tk.Frame):
    """A coloured dot plus a text label, e.g.  (green dot) CONNECTED."""

    def __init__(self, parent):
        super().__init__(parent, bg=config.BG)
        self._canvas = tk.Canvas(self, width=16, height=16, bg=config.BG, highlightthickness=0)
        self._canvas.pack(side="left")
        # create_oval(x1, y1, x2, y2) draws a circle inside that box
        self._dot = self._canvas.create_oval(2, 2, 14, 14, fill=config.RED, outline="")
        self._label = tk.Label(self, text="DISCONNECTED", bg=config.BG, fg=config.TEXT,
                               font=config.FONT_HEADING)
        self._label.pack(side="left", padx=(6, 0))

    def show(self, text, colour):
        """Change what the indicator displays."""
        self._canvas.itemconfig(self._dot, fill=colour)   # recolour the dot
        self._label.config(text=text)
