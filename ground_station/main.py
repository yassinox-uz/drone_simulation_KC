"""main.py - the entry point. Run this file:   python main.py

It does only three things: create the window, build the app inside it, start the event loop.
"""

import tkinter as tk

from app_window import GroundStationApp


def main():
    root = tk.Tk()              # the empty window
    GroundStationApp(root)      # fill it with our interface
    root.mainloop()             # wait for clicks/timers until the window is closed


if __name__ == "__main__":
    main()
