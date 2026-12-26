"""The errors of the worker processes (Text to 3D, Music, Brain activity, Python functions) in the language of the program.
A worker runs in another Python and knows nothing of the program: it sends its message in English and, next to it, the same
message as a template and its values: {"template": "the file {file} is missing", "values": {"file": "a.py"}} (a value can be
a message too). Here they are put together in the right language. It is not a block.

    tradotto(event, key) -> the message to show; without a template, the text under key as it arrived"""
from lingua import port, t

__all__ = ["tradotto"]


def _uno(m):
    valori = {k: _uno(v) if isinstance(v, dict) and "template" in v else port(v) if k == "phase" else v
              for k, v in (m.get("values") or {}).items()}
    return t(str(m["template"]), **valori)


def tradotto(evento, chiave="messaggio"):
    try:
        if isinstance(evento.get("template"), str):
            return _uno(evento)
    except (KeyError, IndexError, ValueError, TypeError):  # a template that does not match its values
        pass
    return evento.get(chiave)
