"""A line in the program's log. The log is the owner's: it is in the program's language also while a request of a page in
another language is being served."""
import lingua

__all__ = ["registra"]


def registra(log, testo, /, **valori):
    """The text is marked with N_, the values are those of its fields."""
    with lingua.request(None):
        log(lingua.t(testo, **valori))
