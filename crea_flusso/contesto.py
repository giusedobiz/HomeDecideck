"""What the LLM knows of the area when it designs a flow: the saved modules (name, what they are for, variables, outputs
with the possible values) and the saved flows (for Loop and Video). Short texts with a cap: the prompt of a local LLM is
paid in seconds, and an area with many modules must not fill the context. Pure functions."""
import lingua
from lingua import t

__all__ = ["ELENCO_MODULI", "DESCRIZIONE_RIGA", "uscite_modulo", "testo_moduli", "testo_flussi",  # it: names
           "riassunto_modulo"]  # it: names

ELENCO_MODULI = 60      # listed modules (in order of name, as the store gives them)
DESCRIZIONE_RIGA = 160  # characters of the description of a module in the prompt
FLUSSI_MAX = 40


def uscite_modulo(t):
    """[(name, type, values)] of the questions of a module: type yes/no, choice or level, the values as a wire sees them."""
    out = []
    for q in (t or {}).get("questions") or []:
        if q.get("type") == "predicate":
            out.append((q["name"], "sì/no", ["sì", "no"]))  # it: stored values, what a wire carries
        elif q.get("type") == "choice":
            out.append((q["name"], "scelta", [c.get("value") for c in q.get("choices") or []]))  # it: internal type
        elif q.get("type") == "score":
            out.append((q["name"], "livello", [lv.get("label") for lv in q.get("levels") or []]))
    return out


def riassunto_modulo(t):
    """A line for the prompt: name, description, variables and outputs."""
    desc = " ".join(str(t.get("description") or "").split())[:DESCRIZIONE_RIGA]
    uscite = []
    for nome, tipo, valori in uscite_modulo(t):
        if tipo == "sì/no":  # it: internal type
            uscite.append(lingua.t("{name} (yes/no)", name=nome))
        elif tipo == "scelta":  # it: internal type
            uscite.append(lingua.t("{name} (choice: {values})", name=nome, values=", ".join(map(str, valori))))
        else:
            uscite.append(lingua.t("{name} (level {values})", name=nome,
                                   values=", ".join(f"{i}={v}" for i, v in enumerate(valori))))
    variabili = ", ".join(t.get("variables") or []) or lingua.t("none##variables")
    return f"- {t['name']}" + (f": {desc}" if desc else "") + lingua.t(
        "\n  variables: {vars}\n  outputs: {outputs}", vars=variabili, outputs="; ".join(uscite))


def testo_moduli(moduli):
    """The list of the modules of the area for the prompt (at most ELENCO_MODULI, then how many are missing)."""
    moduli = [t for t in moduli or [] if isinstance(t, dict) and t.get("name")]
    if not moduli:
        return lingua.t("(no module: create them with crea_moduli)")
    righe = [riassunto_modulo(t) for t in moduli[:ELENCO_MODULI]]
    if len(moduli) > ELENCO_MODULI:
        righe.append(t("(and {n} other modules not listed)", n=len(moduli) - ELENCO_MODULI))
    return "\n".join(righe)


def testo_flussi(flussi):
    """The names (and descriptions) of the saved flows, which can be the body of Loop and Video."""
    flussi = [f for f in flussi or [] if isinstance(f, dict) and f.get("name")]
    if not flussi:
        return t("(none)##list")
    righe = [t("- {name}: inputs {inputs}", name=f["name"], inputs=", ".join(f.get("inputs") or []) or t("none##input"))
             + (f" ({' '.join(str(f.get('description')).split())[:DESCRIZIONE_RIGA]})" if f.get("description") else "")
             for f in flussi[:FLUSSI_MAX]]
    if len(flussi) > FLUSSI_MAX:
        righe.append(t("(and {n} others)", n=len(flussi) - FLUSSI_MAX))
    return "\n".join(righe)
