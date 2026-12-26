"""System area 🔒: the internal area of the program, with the padlock. It holds only modules and flows of the system (the
first one will be the calibration of the decision models), the program writes them and from the page and the API they can only
be looked at, run and copied to another area to change them. It cannot be renamed or deleted.

Here there are only the rules (pure, testable by themselves); aree.py keeps it in the list, the program refuses the writes with
check_writable and the page draws it with the padlock (field locked)."""
from lingua import t

SYSTEM, SYSTEM_NAME = "system", "System"
AREA = {"id": SYSTEM, "name": SYSTEM_NAME, "locked": True}


def message():
    return t("the System area belongs to the program: you can look at it, run it and copy it to another area, not change it. "
             "To change one of its modules or flows copy it to another area")


def __getattr__(name):  # sistema.MESSAGE is worked out when it is shown: it is in the language of that moment
    if name == "MESSAGE":
        return message()
    raise AttributeError(name)


def is_locked(area):
    """area: id or dict of the list. True for the System area (and for an area marked locked, if one day there are any)."""
    if isinstance(area, dict):
        return area.get("id") == SYSTEM or area.get("locked") is True
    return area == SYSTEM


def check_writable(area):
    """Raises ValueError (with a readable text) if the area cannot be written to."""
    if is_locked(area):
        raise ValueError(message())


def ensure(areas):
    """The list of the areas with the System area at the end, always with the right name and padlock (an aree.json written by
    hand or an old one does not remove it and does not change it). Returns a new list."""
    others = [dict(a) for a in areas if a.get("id") != SYSTEM]
    found = next((a for a in areas if a.get("id") == SYSTEM), {})
    return others + [{**found, **AREA}]
