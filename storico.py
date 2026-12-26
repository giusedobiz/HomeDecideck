"""History of the runs: every flow, Evaluate on the page, saved module and call from the API, with the steps in order, the
times, the tokens of the context, the pieces, the models and the outcome. Measurements only: the texts (input, prompt,
answers) are never saved. One file per day in storico/YYYY-MM-DD.jsonl (one line per run), kept KEEP_DAYS days.

The chain of a run reads like
    decision(d1-3b · ctx 3,828 tokens · 300 ms) → component merge → decision(cloudflare_clef · ctx 53,929 tokens · 1.2 s) → store
and a module with its questions divided into parallel calls (speed of the modules, ottimizza) like
    decision(d1-3b · 4 groups · 21,000 tokens · 1.1 s)"""
import json
import os
import threading
import time
from pathlib import Path

import lingua
import storico_indice
from lingua import N_, t

KEEP_DAYS = 30
LIST_LIMIT = 200
DIRETTE = "domande dirette"  # it: stored value (the name of a call from the API, that has no module)
MOSTRATI = {DIRETTE: N_("direct questions")}
STEP_NAMES = {"module": "decision", "decision": "decision", "llm": "llm", "http": "http", "condition": "condition",
              "merge": "component merge", "switch": "component switch", "transform": "component transform",
              "calc": "component calc", "parse": "component parse", "output": "store"}
STEP_FIELDS = ("type", "title", "model", "ms", "tokens_in", "tokens_out", "chars_in", "pieces", "groups", "status", "branch",
               "error")


def fmt_int(n):
    return lingua.number(f"{int(n):,}")


def fmt_ms(ms):
    return f"{round(ms)} ms" if ms < 1000 else lingua.number(f"{ms / 1000:.1f}") + " s"


def step_text(step):
    name = STEP_NAMES.get(step.get("type"), lingua.port(step.get("type") or "?"))
    parts = []
    if name in ("decision", "llm") and step.get("model"):
        parts.append(step["model"])
    pieces = step.get("pieces") or 0
    groups = step.get("groups") or 0
    if groups > 1:  # questions divided into parallel calls (speed of the modules)
        parts.append(t("{n} groups", n=groups))
    if step.get("tokens_in"):  # in pieces or in groups: the sum of the tokens of all the calls, not a context
        n = fmt_int(step["tokens_in"])
        parts.append(t("{n} tokens in {pieces} pieces", n=n, pieces=pieces) if pieces > 1
                     else t("{n} tokens", n=n) if groups > 1 else t("ctx {n} tokens", n=n))
    ms = step.get("ms")
    tool = name.startswith("component") or name in ("store", "condition")
    if ms is not None and step.get("status") != "skipped" and (not tool or ms >= 1000):  # instant: only if it matters
        parts.append(fmt_ms(ms))
    if pieces > 1 and not step.get("tokens_in"):
        parts.append(t("{n} pieces", n=pieces))
    if step.get("status") == "skipped":
        parts.append(t("skipped"))
    elif step.get("status") == "error":
        parts.append(t("error"))
    return f"{name}({' · '.join(parts)})" if parts else name


def chain(entry):
    return " → ".join(step_text(s) for s in entry.get("steps") or [])


def _clean_step(step):
    return {k: step[k] for k in STEP_FIELDS if step.get(k) not in (None, "")}


def _mostrata(item):
    """An entry as it is shown: with its chain, and the names of the program in the current language."""
    name = item.get("name")
    return {**item, **({"name": t(MOSTRATI[name])} if name in MOSTRATI else {}), "chain": chain(item)}


class Storico:
    def __init__(self, base_dir):
        self.dir = Path(base_dir) / "storico"
        self.lock = threading.Lock()
        self._indice, self._indice_lock = storico_indice.Indice(self._contiene), threading.Lock()
        self._last_id = 0
        self._prune()

    def _prune(self):
        self._pulito = time.strftime("%Y-%m-%d")
        cutoff = time.strftime("%Y-%m-%d", time.localtime(time.time() - KEEP_DAYS * 86400))
        for f in self.dir.glob("*.jsonl") if self.dir.exists() else ():
            if f.stem < cutoff:
                try:
                    f.unlink()
                except OSError:
                    pass

    def _new_id(self):
        new = max(time.time_ns() // 1000, self._last_id + 1)  # growing even with several runs in the same instant
        self._last_id = new
        return new

    def record(self, entry):
        """Adds a run. entry: kind (flow, module, api), name, area, ms, status (ok/error/interrotto), error, steps, label,
        group, row. Works out id, time and totals; keeps only the known fields (never texts)."""
        steps = [_clean_step(s) for s in entry.get("steps") or []]
        status = entry.get("status") or ("error" if any(s.get("status") == "error" for s in steps) else "ok")
        with self.lock:
            item = {"id": self._new_id(), "at": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": entry.get("kind") or "api",
                    "name": str(entry.get("name") or "")[:200], "area": entry.get("area") or "generale",
                    "ms": round(float(entry.get("ms") or sum(s.get("ms") or 0 for s in steps)), 1), "status": status,
                    "tokens_in": sum(s.get("tokens_in") or 0 for s in steps),
                    "tokens_out": sum(s.get("tokens_out") or 0 for s in steps), "steps": steps}
            for k in ("error", "label", "group", "source"):
                if entry.get(k):
                    item[k] = str(entry[k])[:300]
            if isinstance(entry.get("row"), int) and not isinstance(entry["row"], bool):
                item["row"] = entry["row"]  # row of the CSV (with group)
            riga, file = json.dumps(item, ensure_ascii=False) + "\n", self.dir / f"{item['at'][:10]}.jsonl"
            try:
                try:
                    fh = open(file, "a", encoding="utf-8")
                except FileNotFoundError:  # the first time: checking the folder at every run costs as much as writing
                    self.dir.mkdir(parents=True, exist_ok=True)
                    fh = open(file, "a", encoding="utf-8")
                with fh:
                    fh.write(riga)
            except OSError:
                pass  # the history must never make a run fail
        if item["at"][:10] != self._pulito:  # the first run of a new day, at whatever time
            self._prune()
        return item

    @staticmethod
    def _contiene(item, text):
        """The search of the page: name, label, area, error, kind and group, or the chain of the steps."""
        vista = _mostrata(item)
        campi = " ".join(str(vista.get(k) or "") for k in ("name", "label", "area", "error", "kind", "group"))
        return text in campi.casefold() or text in vista["chain"].casefold()

    def list(self, filters=None, limit=LIST_LIMIT, before=None):
        f = filters or {}
        limit = max(1, min(int(limit or LIST_LIMIT), 2000))
        out, more = [], False
        totals = {"count": 0, "errors": 0, "ms": 0.0, "tokens_in": 0, "tokens_out": 0}
        with self._indice_lock:  # the runs are recorded in the meantime: record uses another lock
            files = sorted(self.dir.glob("*.jsonl"), reverse=True) if self.dir.exists() else []
            # the texts searched (name, chain) depend on the language: one index each
            for file in self._indice.file(files, str(f.get("text") or "").strip().casefold(), lingua.language()):
                gruppi = file.scelti(f)
                for riuscite, g in gruppi:
                    totals["count"] += g.n
                    totals["errors"] += 0 if riuscite else g.n
                    totals["ms"] += g.ms
                    totals["tokens_in"] += g.tokens_in
                    totals["tokens_out"] += g.tokens_out
                if not more and gruppi:
                    for item in file.voci(gruppi, before or None):
                        if len(out) == limit:
                            more = True
                            break
                        out.append(_mostrata(item))
        totals["ms"] = round(totals["ms"], 1)
        return {"entries": out, "more": more, "totals": totals}

    def clear(self):
        with self._indice_lock, self.lock:
            self._indice.svuota()
            for f in self.dir.glob("*.jsonl") if self.dir.exists() else ():
                try:
                    os.remove(f)
                except OSError:
                    pass


def flow_steps(flow, events):
    """Steps of a flow from the events of the engine, in the order they started (without the input)."""
    nodes = {n.get("id"): n for n in flow.get("nodes") or []}
    order, last = [], {}
    for ev in events:
        nid = ev.get("id")
        if ev.get("event") != "node" or nid not in nodes or nodes[nid].get("type") == "start":
            continue
        if nid not in last:
            order.append(nid)
        last[nid] = ev
    steps = []
    for nid in order:
        ev, node = last[nid], nodes[nid]
        meta = ev.get("meta") or {}
        step = {"type": node.get("type"), "title": node.get("title") or node.get("template") or nid,
                "model": meta.get("model") or (ev.get("request") or {}).get("model") or node.get("model"),
                "ms": ev.get("ms"), "tokens_in": meta.get("tokens_in"), "chars_in": meta.get("chars_in"),
                "pieces": meta.get("pieces"), "groups": meta.get("groups"), "status": ev.get("status")}
        if node.get("type") == "llm":
            step["tokens_out"] = (ev.get("outputs") or {}).get("token")
        if "branch" in ev:
            step["branch"] = ev["branch"]
        elif "result" in ev:
            step["branch"] = "vero" if ev["result"] else "falso"  # it: output name
        if ev.get("status") in ("error", "skipped"):
            step["error"] = ev.get("reason")
        if node.get("type") not in ("module", "llm"):
            step.pop("model", None)
        steps.append(step)
    return steps


def decision_meta(model, result, chars_in):
    """Measurements of a System One evaluation: model, tokens of the context (input), characters, pieces, groups."""
    result = result if isinstance(result, dict) else {}
    usage = result.get("usage") or {}
    return {"model": result.get("model") or model, "tokens_in": usage.get("input_tokens"), "chars_in": chars_in,
            "pieces": (result.get("pieces") or {}).get("count"), "groups": (result.get("groups") or {}).get("count")}
