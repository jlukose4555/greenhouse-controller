from .main import control_all

class GreenhouseController:
    """
    Adapter the simulator builds once and then calls every tick. It holds one plain dictionary 
    of memory (self._state) and passes each tick to the control_all function in main.py.
    """

    def __init__(self):
        self._state = {}

    def update(self, readings, setpoints, dt_seconds):
        return control_all(readings, setpoints, dt_seconds, self._state)
