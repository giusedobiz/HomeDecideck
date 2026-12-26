"""Synthetic text for the calibration: a condominium case in realistic prose (like the real measurements of Oct 25-26),
repeated as numbered "forwarded messages" up to the wanted length. Deterministic, so two calibrations of the same
model read the same text. Text and questions are in the language of the program."""
from lingua import N_, t

__all__ = ["PER_TOKEN_TESTO", "testo", "domande",  # it: names
           "elenco_domande"]  # and `DOMANDE`, see __getattr__  # it: names

PER_TOKEN_TESTO = 3.95  # characters per token of this text in Italian (measured on span-02: 3.96; d1-3b: 3.76)

_PARAGRAFI = (
    N_("Subject: claim no. 2026/4471 - water seepage in the stairwell of the condominium at 18 via dei Mille, Bari. "
       "Dear Sirs, the manager of the condominium hereby informs you that since September 3 patches of damp have "
       "appeared on the ceiling of the third floor, right below the roof terrace."),
    N_("On September 9 the technician of the company Edilsud carried out an inspection and found that the bituminous "
       "membrane had come off along the edge of the terrace, with standing water near the drain outlets blocked "
       "by leaves and debris. According to the technician the damage got worse with the storms of the second week of the "
       "month."),
    N_("Mrs. Rossi, owner of apartment 7, complains that the water has also seeped into the bedroom, where the "
       "plaster has swollen and the chipboard back of a built-in wardrobe has been damaged. She asks the "
       "condominium to pay for the repairs inside and for the replacement of the wardrobe."),
    N_("Three quotes were requested for the new waterproofing: Edilsud offers 14,800 euros plus "
       "VAT with a ten-year warranty, Costruzioni Levante 12,350 euros plus VAT with a five-year warranty, the company "
       "Mariani 16,200 euros plus VAT including a new floating floor. None of the works has been assigned yet."),
    N_("The building policy taken out with the insurance company covers damage from piped water, but excludes "
       "damage caused by wear, lack of maintenance and seepage from roofs that are not kept in good order. The "
       "deductible is 500 euros per claim and the limit for finding the fault is 2,000 euros."),
    N_("With a letter of October 6 the company replied that it cannot accept the claim for compensation yet and "
       "asked for the records of the maintenance of the last ten years, the invoices for cleaning the drain outlets and the "
       "photographs taken when the damage was discovered. The case stays on hold until the documents are received."),
    N_("Mr. Bianchi, owner and board member, wrote a rather harsh email in which he accuses the previous management of "
       "negligence and suggests considering a liability action. Other owners instead ask to close the "
       "matter quickly, even by accepting a partial settlement with the company, just to start the works at once."),
    N_("Note that the company has set November 15 as the deadline for sending the additional documents: "
       "after that date the case will be closed without compensation. The ordinary meeting is also called for "
       "November 28, with the approval of the quote for rebuilding the terrace on the agenda."),
)

_DOMANDE = (  # (name, yes/no question): the same as in the "taratura" module of the System area
    (N_("water"), N_("Does the text mention water seepage?")),
    (N_("paid"), N_("Has the condominium already paid a company for the complete rebuilding of the terrace?")),
    (N_("rejection"), N_("Has the insurance company rejected the compensation for good?")),
    (N_("deadline"), N_("Is there a precise deadline for sending documents?")),
    (N_("fire"), N_("Does the text mention a fire?")),
    (N_("legal"), N_("Does anyone suggest a liability action?")),
    (N_("injured"), N_("Are any people injured?")),
    (N_("over10k"), N_("Is the lowest quote higher than 10,000 euros?")),
    (N_("meeting"), N_("Has a meeting been called?")),
    (N_("deductible"), N_("Does the policy have a deductible?")),
)


def elenco_domande():
    """The questions of the calibration [(name, question)] in the language of the program."""
    return tuple((t(nome), t(domanda)) for nome, domanda in _DOMANDE)


def __getattr__(nome):  # DOMANDE when it is read: at import the language of the program is not known yet
    if nome == "DOMANDE":  # it: stored value
        return elenco_domande()
    raise AttributeError(nome)


def testo(token, sale="", per_token=PER_TOKEN_TESTO):
    """About `token` tokens of text (at least one paragraph), with the salt at the top (one line) if given."""
    voluti = max(1, int(token * per_token))
    paragrafi = [t(p) for p in _PARAGRAFI]
    righe, i = [f"[{sale}]"] if sale else [], 0
    lunghezza = len(righe[0]) if righe else 0
    while lunghezza < voluti:
        if i and i % len(paragrafi) == 0:
            righe.append(t("--- Forwarded message no. {n} (copy for information) ---", n=i // len(paragrafi)))
            lunghezza += len(righe[-1]) + 2
        righe.append(paragrafi[i % len(paragrafi)])
        lunghezza += len(righe[-1]) + 2
        i += 1
    return "\n\n".join(righe)[:voluti] if lunghezza > voluti * 1.02 else "\n\n".join(righe)


def domande(n, elenco=None):
    """The first n yes/no questions in the System One format ({name: {"type": "noul", "instructions"}})."""
    elenco = list(elenco or elenco_domande())
    return {nome: {"type": "noul", "instructions": testo_d} for nome, testo_d in elenco[:max(1, n)]}
