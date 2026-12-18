"""connection.py - the (fake) link between the ground station and the drone.

There is no real radio here. This module only remembers WHICH STATE the link is in
and tells the rest of the app when it changes. This pattern is called a "callback":
other code says "call me when something changes" and we call it.

States:  DISCONNECTED  ->  CONNECTING  ->  CONNECTED
"""

DISCONNECTED = "DISCONNECTED"
CONNECTING = "CONNECTING"
CONNECTED = "CONNECTED"


class Connection:
    def __init__(self, root, delay_ms, on_change):
        """
        root      : the Tk window (we need it for root.after, Tkinter's timer)
        delay_ms  : how long the pretend 'connecting' phase lasts
        on_change : function to call with the new state whenever it changes
        """
        self._root = root
        self._delay_ms = delay_ms
        self._on_change = on_change
        self._timer_id = None
        self.state = DISCONNECTED

    def _set_state(self, new_state):
        self.state = new_state
        self._on_change(new_state)          # tell whoever is listening

    def connect(self):
        if self.state != DISCONNECTED:
            return                           # ignore clicks while already busy
        self._set_state(CONNECTING)
        # root.after(ms, function) = "run this function once, ms milliseconds from now"
        self._timer_id = self._root.after(self._delay_ms, self._finish_connect)

    def _finish_connect(self):
        self._timer_id = None
        self._set_state(CONNECTED)

    def disconnect(self):
        if self._timer_id is not None:       # cancel a half-finished connect
            self._root.after_cancel(self._timer_id)
            self._timer_id = None
        self._set_state(DISCONNECTED)

    def toggle(self):
        """One button for both actions."""
        if self.state == DISCONNECTED:
            self.connect()
        else:
            self.disconnect()
