"""The window of the program, one file for each part. Only tkinter and the standard library.

    stile.py         colours, sizes, letters and the look of every control
    forme.py         the small pictures the controls are made of, drawn here at the scale of the screen
    parti.py         pieces used by every view: scrolling view, section, long note, switch, folding part
    navigazione.py   the list of the views on the left, each with its state, and the line at the bottom
    stato.py         what is on and what is off, in words: the same for the list, the title and the diagram
    diagramma.py     the 3D diagram of the first view, from the pictures in figure/
    tela.py          a canvas that draws cards, buttons, switches and lists, and what can be pressed on it
    qr.py            the QR of the address; consentiti.py  the window of the allowed models
    panoramica.py, modelli.py, casa.py, internet.py, cloud.py, attivita.py, preferenze.py    one view each

A view is a function costruisci(vista, app): it draws the controls and leaves in app the ones the program reads or changes."""
