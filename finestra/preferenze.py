"""Settings view: language, folders of the results, password for the Python functions."""
from tkinter import ttk

import finestra_password_python
import lingua
from finestra.parti import Testo, tasti
from finestra.stile import Lettere, px
from lingua import t


def costruisci(vista, app):
    p = app.programma
    language = vista.sezione(t("Language"), t("The window changes at the next start, the page at the next load."))
    app.language_box = ttk.Combobox(language, values=list(lingua.LANGUAGES.values()), state="readonly", width=16, font=Lettere.text)
    app.language_box.set(lingua.LANGUAGES[lingua.language()])
    app.language_box.grid(row=0, column=0, sticky="w")
    app.language_box.bind("<<ComboboxSelected>>", lambda e: app.change_language())

    folders = vista.sezione(t("Folders"), t("Where the page saves on this PC."))
    for i, (name, note, folder, command) in enumerate((
            (t("CSV files"), t("Input and results of every run."), p.CSV_DIR, app.open_csv_folder),
            (t("Results"), t("One row per run, from the Save results blocks."), p.OUTPUTS_DIR, app.open_outputs_folder))):
        row = ttk.Frame(folders)
        row.grid(row=i, column=0, sticky="ew", pady=(0, px(12)))
        row.columnconfigure(0, weight=1)
        ttk.Label(row, text=name).grid(row=0, column=0, sticky="w")
        Testo(row, f"{note} {folder}", "Hint.TLabel").grid(row=1, column=0, sticky="ew")
        ttk.Button(row, text=t("Open"), command=command).grid(row=0, column=1, rowspan=2, padx=(px(12), 0))

    python = vista.sezione(t("Python functions"), t("Without a password they are written only on this PC, in the funzioni folder."))
    row, _ = tasti(python, (t("Password to edit them from the page…"),
                            lambda: finestra_password_python.Riquadro(app.root, app.cfg, app.save_python_password, app.log)))
    row.grid(row=0, column=0, sticky="w")
