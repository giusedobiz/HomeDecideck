"""The outputs of the Brain activity block (tribe.py) from the report of TRIBE + tribe_singolo: the signals over time in
CSV, one row per construct and per composite in CSV, the complete JSON, a short summary for a decision model or an LLM and
saving on request in risultati/tribe. It is not a block and does not use the model: it can be tested without a GPU.

Unit: z against random groups of parcels of the SAME stimulus (0 = like the typical cortex, +1 = above 84% of the random
groups). They are relative comparisons of the "average subject", not absolute measurements nor business KPIs."""
import csv
import io
import json
import re
import time
import uuid
from pathlib import Path

from lingua import port, t

__all__ = ["COMPOSTI", "SCELTE", "segnali_csv", "costrutti_csv", "riassunto", "punti_deboli", "uscite", "salva"]  # it: names

COMPOSTI = ("engagement", "impact", "efficiency", "persuasion_index", "social_understanding")
SCELTE = {"valenza": ("positive", "neutral", "negative"), "approach": ("approach", "neutral", "avoidance"),
          "wanting": ("high", "average", "low"), "modalita": ("visual", "balanced", "auditory")}
TRASCRIZIONE_RIASSUNTO = 600


def _testo_csv(righe):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerows(righe)
    return buf.getvalue()


def segnali_csv(rapporto):
    """One second per row: t, then the z of every construct and composite (the columns of the chart over time)."""
    t = rapporto["tempo"]["t"]
    nomi = list(rapporto["tempo"]["z"])
    righe = [["t"] + nomi]
    for i, secondo in enumerate(t):
        righe.append([f"{secondo:g}"] + [rapporto["tempo"]["z"][n][i] for n in nomi])
    return _testo_csv(righe)


def costrutti_csv(rapporto):
    """One row per construct (18) and per composite: z, percentile, verdict, confidence, hook, peak, drop."""
    colonne = ["tipo", "nome", "z", "percentile", "verdetto", "etichetta", "affidabilita", "confidenza_paper",
               "confidenza_video", "aggancio", "picco", "t_picco", "minimo", "t_minimo", "calo_da", "calo_a",
               "calo_ampiezza", "tenuta", "modulazione", "z_unico"]
    righe = [colonne]
    for r in rapporto["records"]:
        tp = r.get("tempo") or {}
        calo = tp.get("calo") or {}
        righe.append(["costrutto", r["name"], r["norm_value"], r.get("percentile"), r["verdict"], r.get("verdict_label"),
                      r["reliability"], r.get("confidence_pct"), r.get("confidenza_video"), tp.get("aggancio"),
                      tp.get("picco"), tp.get("t_picco"), tp.get("minimo"), tp.get("t_minimo"), calo.get("da"),
                      calo.get("a"), calo.get("ampiezza"), tp.get("tenuta"), tp.get("modulazione"), r.get("z_unico")])
    for nome, c in rapporto["composites"].items():
        tp = c.get("tempo") or {}
        calo = tp.get("calo") or {}
        valore = c.get("value", c.get("balance"))
        righe.append(["composto", nome, valore, c.get("percentile"), c.get("verdict", c.get("dominant")), "",
                      c.get("reliability"), "", "", tp.get("aggancio"), tp.get("picco"), tp.get("t_picco"),
                      tp.get("minimo"), tp.get("t_minimo"), calo.get("da"), calo.get("a"), calo.get("ampiezza"),
                      tp.get("tenuta"), tp.get("modulazione"), ""])
    return _testo_csv(["" if v is None else v for v in riga] for riga in righe)


def punti_deboli(rapporto):
    """The strong drops of the key constructs, in seconds; empty if there are none."""
    return "; ".join(t("{name} drops by {z} z from second {start} to {end}", name=p["costrutto"], z=f"{p['ampiezza']:.1f}",
                       start=f"{p['da']:g}", end=f"{p['a']:g}")
                     for p in rapporto.get("punti_deboli") or [])


def riassunto(rapporto):
    """A few lines for a module or an LLM: verdicts, composites, the highest and lowest constructs, drops, words."""
    sorg = rapporto.get("sorgente") or {}
    v, c = rapporto["verdicts"], rapporto["composites"]
    rec = sorted(rapporto["records"], key=lambda r: -r["norm_value"])
    alti = [f"{r['name']} {r['norm_value']:+.2f}" for r in rec if r["verdict"] == "high"]
    bassi = [f"{r['name']} {r['norm_value']:+.2f}" for r in reversed(rec) if r["verdict"] == "low"]
    valenza = v["valence"]
    righe = [
        t("TRIBE v2: predicted brain activity (average subject), z against the cortex of the same stimulus (0 = typical, "
          "±1 = outside 16% of the random groups)."),
        t("Stimulus: {type} {name}, {s} s; dominant channel: {channel} ({balance}).", type=port(sorg.get("tipo", "?")),
          name=sorg.get("nome", ""), s=f"{rapporto['meta'].get('durata_s', 0):g}", channel=c["modality"]["dominant"],
          balance=f"{c['modality']['balance']:+.2f}"),
        t("Verdicts: valence {valence} ({balance}), approach {approach}, wanting {wanting} (proxy).",
          valence=valenza["verdict"], balance=f"{valenza['valence_balance']:+.2f}", approach=v["approach"]["verdict"],
          wanting=v["wanting"]["verdict"]),
        t("Composites: ") + ", ".join(f"{n} {c[n]['value']:+.2f} ({c[n]['verdict']})" for n in COMPOSTI) + ".",
        t("High: ") + (", ".join(alti) or t("none##constructs")) + ".",
        t("Low: ") + (", ".join(bassi) or t("none##constructs")) + ".",
        t("Hook in the first seconds: ") + ", ".join(
            f"{n} {c[n]['tempo']['aggancio']:+.2f}" for n in ("engagement", "persuasion_index")) + ".",
        t("Weak points: ") + (punti_deboli(rapporto) or t("no strong drop")) + ".",
    ]
    parole = (rapporto.get("trascrizione") or "").strip()
    if parole:
        corte = parole if len(parole) <= TRASCRIZIONE_RIASSUNTO else parole[:TRASCRIZIONE_RIASSUNTO].rsplit(" ", 1)[0] + " …"
        righe.append(t('Words: "{words}"', words=corte))
    righe.append(t("Limits: relative units; the PROXY constructs do not see amygdala, accumbens and hippocampus."))
    return "\n".join(righe)


def uscite(rapporto):
    """All the outputs of the block except "file"."""
    v, c = rapporto["verdicts"], rapporto["composites"]
    return {
        "valenza": v["valence"]["verdict"], "approach": v["approach"]["verdict"], "wanting": v["wanting"]["verdict"],
        "modalita": c["modality"]["dominant"],
        **{n: c[n]["value"] for n in COMPOSTI},
        "durata": rapporto["meta"].get("durata_s"),
        "riassunto": riassunto(rapporto), "punti_deboli": punti_deboli(rapporto),
        "trascrizione": rapporto.get("trascrizione") or "",
        "segnali_csv": segnali_csv(rapporto), "costrutti_csv": costrutti_csv(rapporto),
        "json": json.dumps(rapporto, ensure_ascii=False),
    }


def salva(cartella, nome, rapporto, formato="entrambi", orologio=time.time):
    """Writes the JSON and/or the two CSV files in risultati/tribe; returns the paths separated by "; "."""
    cartella = Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", nome or "tribe")[:40] or "tribe"
    adesso = orologio()  # milliseconds and a random piece: two saves in the same second do not overwrite each other
    base = (f"{base}_{time.strftime('%Y%m%d-%H%M%S', time.localtime(adesso))}{int(adesso * 1000) % 1000:03d}"
            f"_{uuid.uuid4().hex[:4]}")
    scritti = []
    if formato in ("json", "entrambi"):
        p = cartella / f"{base}.json"
        p.write_text(json.dumps(rapporto, ensure_ascii=False, indent=1), encoding="utf-8")
        scritti.append(p)
    if formato in ("csv", "entrambi"):
        for suffisso, testo in (("segnali", segnali_csv(rapporto)), ("costrutti", costrutti_csv(rapporto))):
            p = cartella / f"{base}_{suffisso}.csv"
            p.write_text(testo, encoding="utf-8")
            scritti.append(p)
    return "; ".join(str(p) for p in scritti)
