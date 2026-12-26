"""The examples of the Forecast block (Timestral) in the "Time series" area: simple flows and mixed flows (HTTP requests,
modules with the decision model, LLM, conditions, Switch, covariates), plus the modules they use. The program writes them only
once, when Timestral is allowed (at the first start or at the first page after allowing it); the mark is in
aree.json (semi), not in the area: if you delete the area or an example, they do not come back. A new version of the examples
(VERSIONE) only adds the missing ones, without touching the existing ones.

The positions on the canvas are computed by crea_flusso.bozza.disponi (in columns, along the wires). Texts and names in English
here, translated by lingue/<code>/data."""
import esempi_area
from crea_flusso.bozza import disponi
from lingua import N_

__all__ = ["VERSIONE", "SEME", "semina"]  # and `AREA`, `MODULI`, `FLUSSI`: see __getattr__

VERSIONE, SEME = 1, "serie"
_AREA = "Time series"
SERIE_PROVA = ("112, 118, 132, 129, 121, 135, 148, 148, 136, 119, 104, 118, 115, 126, 141, 135, 125, 149, 170, 170, 158, "
               "133, 114, 140, 145, 150, 178, 163, 172, 178, 199, 199, 184, 162, 146, 166")  # passengers, monthly


def _filo(da, uscita, a, ingresso):
    return {"from": da, "output": uscita, "to": a, "input": ingresso}


def _previsione(nid, titolo, orizzonte=12, **campi):
    return {"id": nid, "type": "timestral", "title": titolo, "orizzonte": orizzonte, "banda": "80", "soglia": 1,
            "log": False, "contesto": 2048, "campo": "", "inputs": [], "values": {}, **campi}


def _salva(nid, file, colonne, **campi):
    return {"id": nid, "type": "output", "file": file, "format": "csv", "columns": colonne, "values": {}, **campi}


def _flusso(nome, descrizione, ingressi, nodi, fili):
    nodi = [{"id": "start", "type": "start"}] + nodi
    return {"name": nome, "description": descrizione, "inputs": ingressi, "nodes": disponi(nodi, fili), "links": fili}


# output of the Forecast block -> variable or column
_NOMI = {"tendenza": "trend", "variazione": "change", "finale": "final", "ultimo": "last", "prossimo": "next",
         "previsione": "forecast", "incertezza": "uncertainty", "prob_sale": "rise_probability"}


def _uscite(da, a, *uscite):
    """The wires of those outputs of the forecast `da` to the block `a`, with their English names."""
    return [_filo(da, k, a, _NOMI[k]) for k in uscite]


_MODULI = [
    {"name": "rate_intervention", "model": "", "state_format": "text",
     "description": "From the forecast of the consumption and the operator's notes: is an intervention needed? with what "
                    "priority?",
     "input": "Forecast of the consumption: {{forecast_text}}\nOperator's notes: {{notes}}",
     "questions": [
         {"type": "predicate", "name": "intervention_needed",
          "instructions": "Is a technical intervention needed in the next few days?",
          "if_true": "consumption rising sharply, very uncertain, or a fault in the notes", "if_false": "normal trend"},
         {"type": "score", "name": "priority", "instructions": "With what priority should the intervention be made?",
          "levels": [{"label": "low", "description": "it can be scheduled"},
                     {"label": "medium", "description": "within the week"},
                     {"label": "high", "description": "at once"}]}]},
    {"name": "decide_reorder", "model": "", "state_format": "text",
     "description": "From the forecast of the sales and the stock: what to do with the warehouse",
     "input": "Forecast of the sales: {{summary}}\nCurrent stock: {{stock}}",
     "questions": [
         {"type": "choice", "name": "action", "instructions": "What is the best thing to do with the warehouse?",
          "choices": [{"value": "none", "description": "the stock is enough"},
                      {"value": "normal_reorder", "description": "reorder with the usual timing"},
                      {"value": "urgent_reorder", "description": "the stock runs out before the next reorder"}]},
         {"type": "predicate", "name": "stockout_risk", "instructions": "Is the stock at risk of running out?",
          "if_true": "the expected sales exceed the stock", "if_false": "the stock covers the expected sales"}]},
]

_FLUSSI = [
    # ---- simple ones
    _flusso("ts_simple_forecast",
            f"Simple: the next 12 values of a series, saved in a CSV. Try it with series = {SERIE_PROVA[:60]}...",
            ["series"],
            [_previsione("p1", "forecast"),
             _salva("o1", "ts_forecasts", ["trend", "change", "final", "forecast"])],
            [_filo("start", "series", "p1", "serie"),
             *_uscite("p1", "o1", "tendenza", "variazione", "finale", "previsione")]),
    _flusso("ts_rise_alert",
            "Simple: if it is likely (≥ 70%) that the series in 6 steps is above the last value, it writes down an alert.",
            ["series"],
            [_previsione("p1", "forecast", 6),
             {"id": "c1", "type": "condition", "op": "gte", "value": 0.7},
             _salva("o1", "ts_alerts", ["last", "final", "rise_probability"])],
            [_filo("start", "series", "p1", "serie"), _filo("p1", "prob_sale", "c1", "valore"),  # it: names of the blocks
             _filo("c1", "vero", "o1", "@attiva"), *_uscite("p1", "o1", "ultimo", "finale", "prob_sale")]),
    # ---- mixed ones
    _flusso("ts_weather_24h",
            "Mixed: downloads 7 days of hourly temperatures (Open-Meteo), forecasts the next 24 hours and an LLM describes "
            "them. Try it with latitude 45.46 and longitude 9.19 (Milan).",
            ["latitude", "longitude"],
            [{"id": "h1", "type": "http", "title": "temperatures", "method": "GET", "timeout": 30,
              "url": "https://api.open-meteo.com/v1/forecast?latitude={{latitude}}&longitude={{longitude}}"
                     "&hourly=temperature_2m&past_days=7&forecast_days=0",
              "params": [], "headers": [], "body_type": "json", "body": "", "form": [],
              "extract": [["temperatures", "hourly.temperature_2m"]], "values": {}},
             {"id": "c1", "type": "condition", "op": "eq", "value": "sì"},
             _previsione("p1", "next_24_hours", 24, soglia=5),
             {"id": "g1", "type": "llm", "title": "story", "model": "", "system": "", "max_tokens": 200,
              "temperature": 0.3, "reasoning": False, "values": {},
              "prompt": "Write in two sentences how the temperature will change in the next 24 hours. Now: {{last}} °C. "
                        "In 24 hours: {{final}} °C (trend: {{trend}}; sale = rising, scende = falling, stabile = stable). "
                        "Values hour by hour: {{forecast}}"},
             _salva("o1", "ts_weather", ["latitude", "longitude", "last", "final", "trend", "story"])],
            [_filo("start", "latitude", "h1", "latitude"), _filo("start", "longitude", "h1", "longitude"),
             _filo("h1", "ok", "c1", "valore"), _filo("c1", "vero", "p1", "@attiva"),  # it: names of the blocks
             _filo("h1", "temperatures", "p1", "serie"),
             *_uscite("p1", "g1", "ultimo", "finale", "tendenza", "previsione"),
             _filo("start", "latitude", "o1", "latitude"), _filo("start", "longitude", "o1", "longitude"),
             *_uscite("p1", "o1", "ultimo", "finale", "tendenza"), _filo("g1", "testo", "o1", "story")]),  # it: names of the blocks
    _flusso("ts_crypto_trend",
            "Mixed: hourly prices of the last 7 days from CoinGecko, forecast of the next 24 hours on a "
            "logarithmic scale, Switch by trend: the rises in one file, the falls in another. Try it with coin = bitcoin.",
            ["coin"],
            [{"id": "h1", "type": "http", "title": "hourly_prices", "method": "GET", "timeout": 30,
              "url": "https://api.coingecko.com/api/v3/coins/{{coin|url}}/market_chart?vs_currency=eur&days=7",
              "params": [], "headers": [], "body_type": "json", "body": "", "form": [],
              "extract": [["hourly_prices", "prices"]], "values": {}},
             {"id": "c1", "type": "condition", "op": "eq", "value": "sì"},
             _previsione("p1", "price_24h", 24, soglia=2, log=True),
             {"id": "s1", "type": "switch", "title": "trend", "cases": []},
             _salva("o1", "ts_rises", ["coin", "last", "final", "change", "rise_probability"]),
             _salva("o2", "ts_falls", ["coin", "last", "final", "change", "rise_probability"])],
            [_filo("start", "coin", "h1", "coin"), _filo("h1", "ok", "c1", "valore"),  # it: names of the blocks
             _filo("c1", "vero", "p1", "@attiva"), _filo("h1", "hourly_prices", "p1", "serie"),
             _filo("p1", "tendenza", "s1", "valore"),  # it: names of the blocks
             _filo("s1", "sale", "o1", "@attiva"), _filo("s1", "scende", "o2", "@attiva"),
             *[_filo("start", "coin", o, "coin") for o in ("o1", "o2")],
             *[f for o in ("o1", "o2") for f in _uscite("p1", o, "ultimo", "finale", "variazione", "prob_sale")]]),
    _flusso("ts_consumption_intervention",
            "Mixed: forecasts the consumption of the next 7 days, sums it up (Merge) and a module with the decision model "
            "decides whether an intervention is needed, reading the operator's notes too; if so it writes it down with its "
            f'priority. Try it with consumption = {SERIE_PROVA[:40]}... and notes = "strange noise from the compressor".',
            ["consumption", "notes"],
            [_previsione("p1", "consumption_7_days", 7, soglia=5, inputs=[]),
             {"id": "u1", "type": "merge", "title": "summary", "mode": "text", "inputs": [], "values": {},
              "template": "trend {{trend}} (sale = rising, scende = falling, stabile = stable), change {{change}}% in 7 "
                          "days, uncertainty {{uncertainty}}%, probability of a rise {{rise_probability}}"},
             {"id": "m1", "type": "module", "template": "rate_intervention", "model": "", "values": {}},
             {"id": "c1", "type": "condition", "op": "gte", "value": 0.5},
             _salva("o1", "ts_interventions", ["change", "priority", "notes"])],
            [_filo("start", "consumption", "p1", "serie"),
             *_uscite("p1", "u1", "tendenza", "variazione", "incertezza", "prob_sale"),
             _filo("u1", "testo", "m1", "forecast_text"), _filo("start", "notes", "m1", "notes"),  # it: names of the blocks
             _filo("m1", "intervention_needed", "c1", "valore"), _filo("c1", "vero", "o1", "@attiva"),  # it: names of the blocks
             _filo("p1", "variazione", "o1", "change"), _filo("m1", "priority", "o1", "priority"),
             _filo("start", "notes", "o1", "notes")]),
    _flusso("ts_sales_promotions",
            "Mixed: forecasts the sales of the next 4 periods taking the past promotions into account (covariate), then a "
            "module decides the reorder based on the stock; Switch separates the urgent reorders. Try it with sales and "
            "promotions (0/1) of the same length and stock = 300.",
            ["sales", "promotions", "stock"],
            [_previsione("p1", "sales_4_periods", 4, inputs=["promotions"]),
             {"id": "u1", "type": "merge", "title": "summary", "mode": "text", "inputs": [], "values": {},
              "template": "next period {{next}}, in 4 periods {{final}} (trend {{trend}}: sale = rising, scende = falling, "
                          "stabile = stable; {{change}}%), forecast {{forecast}}"},
             {"id": "m1", "type": "module", "template": "decide_reorder", "model": "", "values": {}},
             {"id": "s1", "type": "switch", "title": "action", "cases": []},
             _salva("o1", "ts_urgent_reorders", ["stock", "final", "action"]),
             _salva("o2", "ts_sales", ["final", "trend", "action"])],
            [_filo("start", "sales", "p1", "serie"), _filo("start", "promotions", "p1", "promotions"),
             *_uscite("p1", "u1", "prossimo", "finale", "tendenza", "variazione", "previsione"),
             _filo("u1", "testo", "m1", "summary"), _filo("start", "stock", "m1", "stock"),  # it: names of the blocks
             _filo("m1", "action", "s1", "valore"), _filo("s1", "urgent_reorder", "o1", "@attiva"),  # it: names of the blocks
             _filo("start", "stock", "o1", "stock"), _filo("p1", "finale", "o1", "final"),
             _filo("m1", "action", "o1", "action"),
             _filo("p1", "finale", "o2", "final"), _filo("p1", "tendenza", "o2", "trend"),
             _filo("m1", "action", "o2", "action")]),
    _flusso("ts_compare_series",
            "Mixed: forecasts two series together (they run in parallel), Calculate gives the difference of the final "
            "values and, if the first one exceeds the second, it writes it down. Try it with two series, for example the "
            "revenue of two shops.",
            ["series_a", "series_b"],
            [_previsione("p1", "forecast_a", 12), _previsione("p2", "forecast_b", 12),
             {"id": "k1", "type": "calc", "title": "difference", "inputs": ["a", "b"], "formula": "arrotonda(a - b, 2)",
              "values": {}},
             {"id": "c1", "type": "condition", "op": "gte", "value": 0},
             _salva("o1", "ts_comparisons", ["final_a", "final_b", "difference"])],
            [_filo("start", "series_a", "p1", "serie"), _filo("start", "series_b", "p2", "serie"),
             _filo("p1", "finale", "k1", "a"), _filo("p2", "finale", "k1", "b"),
             _filo("k1", "risultato", "c1", "valore"), _filo("c1", "vero", "o1", "@attiva"),  # it: names of the blocks
             _filo("p1", "finale", "o1", "final_a"), _filo("p2", "finale", "o1", "final_b"),
             _filo("k1", "risultato", "o1", "difference")]),
]


def __getattr__(nome):
    return esempi_area.letto(__name__, nome, AREA=_AREA, MODULI=_MODULI, FLUSSI=_FLUSSI)


def semina(areas, log=lambda testo: None):
    """Writes the "Time series" area with the examples, once per VERSIONE (esempi_area.semina); returns the id of the area or
    None if already done. It never overwrites a module or a flow that is already there (perhaps edited)."""
    return esempi_area.semina(areas, _AREA, SEME, VERSIONE, _MODULI, _FLUSSI, log, N_("Timestral examples"), __name__)
