"""Usage counter: tokens (local and cloud, real and estimated kept apart) and energy of the GPU, per model, for the session
(since the program was started), for today, for the month and since ever.

The program calls record() at every attempt towards a model: the failed ones and every piece of a divided text too (pezzi.py),
never on the merged result, so nothing counts twice. A thread reads the W of the GPU (NVML, otherwise the fallback function:
nvidia-smi) and integrates them into the current 5-minute bucket.

On disk, like storico/: consumi/YYYY-MM-DD.json with the 5-minute buckets of a day (only today's is written again, at most every
SAVE_EVERY seconds and only if it changed) and consumi.json with the calibration characters/token and the totals of the closed
days, kept forever. The daily files stay meter_keep_5m_days days. Measurements only, never texts."""
import ctypes
import json
import os
import threading
import time
from pathlib import Path
from pathlib import Path

from lingua import t
BUCKET_S = 300
COUNTERS = ("requests", "errors", "tok_in", "tok_out", "tok_in_est", "tok_out_est", "req_no_usage")
KEEP_DAYS, KEEP_DAYS_MAX = 90, 400
MIN_CALIBRATION_TOKENS = 20   # smaller samples: the template of the prompt weighs, not the text
RATIO_RANGE = (1.0, 10.0)     # plausible characters per token
RATIO_SANE = (1.5, 8.0)       # outside: dirty calibration (e.g. from System One's tokens multiplied by the questions)
QUESTION_CHARS_PER_TOKEN = 3.5
NO_SENSOR_WAIT = 60.0         # s: without a sensor it tries again every minute (the saves go on)
READ_TRIES = 3


# ---------------------------------------------------------------- measurements of a request
def normalize_usage(usage):
    """(token_in, token_out) from the two dialects: System One input/output_tokens and OpenAI
    prompt/completion_tokens. A missing side stays None (never a fake 0)."""
    if not isinstance(usage, dict):
        return None, None

    def pick(*names):
        for name in names:
            value = usage.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                return int(value)
        return None

    return pick("input_tokens", "prompt_tokens"), pick("output_tokens", "completion_tokens")


def text_chars(obj):
    """Characters of text in a JSON structure (for the estimates): data URLs do not count."""
    if isinstance(obj, str):
        return 0 if obj.startswith("data:") else len(obj)
    if isinstance(obj, dict):
        return sum(text_chars(v) for k, v in obj.items() if k not in ("images", "image_url"))
    if isinstance(obj, (list, tuple)):
        return sum(text_chars(v) for v in obj)
    return 0


def count_images(obj):
    if isinstance(obj, dict):
        n = len(obj["images"]) if isinstance(obj.get("images"), list) else 0
        return n + sum(count_images(v) for k, v in obj.items() if k != "images")
    if isinstance(obj, (list, tuple)):
        return sum(count_images(v) for v in obj)
    return 1 if isinstance(obj, str) and obj.startswith("data:image") else 0


def req_chars(req):
    if not isinstance(req, dict):
        return text_chars(req)
    if req.get("messages"):
        return text_chars(req["messages"])
    return text_chars(req.get("state")) + len(json.dumps(req.get("questions") or {}, ensure_ascii=False))


def resp_chars(result):
    if not isinstance(result, dict):
        return 0
    if result.get("answers") is not None:
        return len(json.dumps(result["answers"], ensure_ascii=False))
    chars = 0
    for choice in result.get("choices") or []:
        message = (choice or {}).get("message") or {}
        chars += len(message.get("content") or "") + len(message.get("reasoning_content") or "")
    return chars or text_chars(result)


def usage_reale(usage, req):
    """usage of a System One evaluation of LM Studio with the real input tokens. LM Studio declares the text once per question
    but reads it only once (measured on 26/10 on the same text: d1-3b 1 question 1,089 tokens, 10 questions 10,889 in almost
    the same time; span-02 1,110 and 11,110): declared = questions x text + questions, real = text + questions. The declared
    value stays in input_tokens_dichiarati (so the correction is not made twice). Without images it is corrected only if the
    result is plausible (RATIO_SANE characters per token). Same usage if there is nothing to correct."""
    if not isinstance(usage, dict) or "input_tokens_dichiarati" in usage:
        return usage
    key = next((k for k in ("input_tokens", "prompt_tokens") if k in usage), None)
    declared = usage.get(key) if key else None
    if not isinstance(declared, (int, float)) or isinstance(declared, bool) or declared <= 0:
        return usage
    questions = req.get("questions") if isinstance(req, dict) else None
    n = len(questions) if isinstance(questions, (dict, list)) else 0
    if n < 1:
        return usage
    if n == 1:  # one question: declared = real; the field is there all the same, so the sums of the groups add up
        return {**usage, "input_tokens_dichiarati": int(declared)}
    q_tokens = len(json.dumps(questions, ensure_ascii=False)) / QUESTION_CHARS_PER_TOKEN
    real = max(round((declared - q_tokens) / n + q_tokens), round(declared / n))
    if not count_images(req):
        chars = req_chars(req)
        sane = lambda tokens: RATIO_SANE[0] <= chars / tokens <= RATIO_SANE[1]  # noqa: E731
        if chars and not sane(real) and sane(declared):
            return usage
    return {**usage, key: int(real), "input_tokens_dichiarati": int(declared)}


def bucket_start(ts=None):
    """Start of the 5-minute bucket (local clock, epoch key)."""
    t = int(time.time() if ts is None else ts)
    lt = time.localtime(t)
    return t - lt.tm_sec - (lt.tm_min % 5) * 60


def day_of(ts):
    return time.strftime("%Y-%m-%d", time.localtime(int(ts)))


def model_key(provider, model):
    """Name of a model as the page sees it: the cloud ones with the prefix of the provider (inception/mercury-2)."""
    return model if provider == "lmstudio" else f"{provider}/{model}"


# ---------------------------------------------------------------- GPU sensor
class NvmlPower:
    """Power of the NVIDIA GPUs in W from NVML (the driver's library) via ctypes: a reading costs a few microseconds, against
    ~45 ms of an nvidia-smi process. Sum of all the cards; None if NVML is not there."""
    source = "NVML"
    LIBS = ("nvml.dll", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll") if os.name == "nt" \
        else ("libnvidia-ml.so.1",)

    def __init__(self):
        self.lib, self.handles, self.failed = None, [], False

    def _open(self):
        for name in self.LIBS:
            try:
                lib = ctypes.CDLL(name)
            except OSError:
                continue
            count = ctypes.c_uint()
            if lib.nvmlInit_v2() != 0 or lib.nvmlDeviceGetCount_v2(ctypes.byref(count)) != 0:
                return False
            for i in range(count.value):
                handle = ctypes.c_void_p()
                if lib.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(handle)) == 0:
                    self.handles.append(handle)
            self.lib = lib
            return bool(self.handles)
        return False

    def __call__(self):
        if self.lib is None:
            if self.failed:
                return None
            try:
                opened = self._open()
            except (OSError, AttributeError):  # old library without the _v2 functions
                opened = False
            if not opened:
                self.failed = True
                return None
        total, read = 0, False
        for handle in self.handles:
            milliwatts = ctypes.c_uint()
            if self.lib.nvmlDeviceGetPowerUsage(handle, ctypes.byref(milliwatts)) == 0:
                total, read = total + milliwatts.value, True
        return total / 1000.0 if read else None

    def memory(self):
        """(MiB in use, MiB in all) of all the cards, None if NVML is not open. The same figures as nvidia-smi."""
        class Memory(ctypes.Structure):  # nvmlMemory_v2_t
            _fields_ = [("version", ctypes.c_uint), *((name, ctypes.c_ulonglong) for name in ("total", "reserved", "free", "used"))]
        used = total = 0
        for handle in self.handles if self.lib else ():
            found = Memory(version=ctypes.sizeof(Memory) | 2 << 24)
            try:
                if self.lib.nvmlDeviceGetMemoryInfo_v2(handle, ctypes.byref(found)) != 0:
                    return None
            except AttributeError:  # old driver
                return None
            used, total = used + found.used, total + found.total
        return (used / 2 ** 20, total / 2 ** 20) if total else None


class GpuPower:
    """W of the GPU: NVML if it is there, otherwise fallback() (in the program: nvidia-smi). source says from where."""

    def __init__(self, fallback=None):
        self.nvml, self.fallback, self.source = NvmlPower(), fallback, None

    def __call__(self):
        watts = self.nvml()
        if watts is None and self.nvml.failed and self.fallback:
            watts = self.fallback()
            self.source = "nvidia-smi" if watts is not None else None
        elif watts is not None:
            self.source = NvmlPower.source
        return watts


# ---------------------------------------------------------------- buckets and totals
def _new_bucket(start):
    return {"bucket_start": start, "span_s": BUCKET_S, "sampled_s": 0.0, "gpu_wh": None, "gpu_w_avg": None,
            "gpu_w_max": None, "gpu_samples": 0, "gpu_source": None, "pc_wh_est": None, "models": {}}


def _num(value, default=0):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def _fix_bucket(key, bucket):
    """Bucket read from a file (also of a previous version or written by hand): None if it cannot be used, otherwise with all
    the fields and the right types."""
    if not str(key).isdigit() or not isinstance(bucket, dict):
        return None
    fixed = _new_bucket(int(key))
    for field in ("sampled_s", "gpu_samples"):
        fixed[field] = _num(bucket.get(field))
    for field in ("gpu_wh", "gpu_w_avg", "gpu_w_max", "pc_wh_est"):
        fixed[field] = _num(bucket.get(field), None)
    fixed["gpu_source"] = bucket.get("gpu_source") if isinstance(bucket.get("gpu_source"), str) else None
    models = bucket.get("models") if isinstance(bucket.get("models"), dict) else {}
    for row_key, row in models.items():
        if isinstance(row, dict):
            fixed["models"][str(row_key)] = {"provider": str(row.get("provider") or "?"), "model": str(row.get("model") or "?"),
                                             "kind": str(row.get("kind") or ""), **{f: _num(row.get(f)) for f in COUNTERS}}
    return fixed


def _merge_bucket(dst, src):
    """Adds a bucket to another one of the same interval (a day already closed that receives data later)."""
    dst["sampled_s"] += src["sampled_s"]
    dst["gpu_samples"] += src["gpu_samples"]
    for field in ("gpu_wh", "pc_wh_est"):
        if src[field] is not None:
            dst[field] = (dst[field] or 0.0) + src[field]
    if src["gpu_w_max"] is not None:
        dst["gpu_w_max"] = max(dst["gpu_w_max"] or 0.0, src["gpu_w_max"])
    if dst["gpu_wh"] is not None and dst["sampled_s"] > 0:
        dst["gpu_w_avg"] = dst["gpu_wh"] * 3600.0 / dst["sampled_s"]
    dst["gpu_source"] = dst["gpu_source"] or src["gpu_source"]
    for key, row in src["models"].items():
        agg = dst["models"].setdefault(key, {**row, **dict.fromkeys(COUNTERS, 0)})
        for field in COUNTERS:
            agg[field] += row[field]
    return dst


def _new_total():
    return {"gpu_wh": None, "sampled_s": 0.0, "buckets": 0, "gpu_w_max": None, "pc_wh_est": None, "models": {}}


def _add_models(dst, rows):
    """Adds rows {provider, model, kind, counters} to dst, one per provider+model."""
    for row in rows:
        key = f"{row.get('provider')}|{row.get('model')}"
        agg = dst.setdefault(key, {"provider": row.get("provider"), "model": row.get("model"), "kind": row.get("kind") or "",
                                   **dict.fromkeys(COUNTERS, 0)})
        for field in COUNTERS:
            agg[field] += _num(row.get(field))


def _add_total(total, part):
    """Adds a total (or a bucket) to total."""
    total["buckets"] += part.get("buckets", 1)
    total["sampled_s"] += _num(part.get("sampled_s"))
    for field in ("gpu_wh", "pc_wh_est"):
        if part.get(field) is not None:
            total[field] = (total[field] or 0.0) + part[field]
    if part.get("gpu_w_max") is not None:
        total["gpu_w_max"] = max(total["gpu_w_max"] or 0.0, part["gpu_w_max"])
    _add_models(total["models"], (part.get("models") or {}).values())
    return total


def _fix_total(total):
    fixed = _new_total()
    if isinstance(total, dict):
        fixed["buckets"] = int(_num(total.get("buckets")))
        fixed["sampled_s"] = _num(total.get("sampled_s"))
        for field in ("gpu_wh", "gpu_w_max", "pc_wh_est"):
            fixed[field] = _num(total.get(field), None)
        rows = [r for r in (total.get("models") or {}).values() if isinstance(r, dict)] \
            if isinstance(total.get("models"), dict) else []
        _add_models(fixed["models"], rows)
    return fixed


def _source(row):
    real = (row.get("tok_in") or 0) + (row.get("tok_out") or 0)
    est = (row.get("tok_in_est") or 0) + (row.get("tok_out_est") or 0)
    return "mista" if real and est else "reali" if real else "stimati" if est else "—"  # it: stored value (in the summaries)


def _view(total, span_s=None):
    """Total ready to be shown: per provider, per model (from the most used) and overall."""
    totals, providers, models = dict.fromkeys(COUNTERS, 0), {}, {}
    for row in total["models"].values():
        agg = providers.setdefault(row["provider"], dict.fromkeys(COUNTERS, 0))
        for field in COUNTERS:
            totals[field] += row[field]
            agg[field] += row[field]
        tokens = row["tok_in"] + row["tok_out"] + row["tok_in_est"] + row["tok_out_est"]
        models[model_key(row["provider"], row["model"])] = {**row, "tokens": tokens, "source": _source(row)}
    span = span_s if span_s is not None else total["buckets"] * BUCKET_S
    return {"gpu_wh": None if total["gpu_wh"] is None else round(total["gpu_wh"], 4),
            "gpu_w_max": total["gpu_w_max"], "sampled_s": round(total["sampled_s"], 1),
            "coverage_pct": round(min(total["sampled_s"] / span * 100, 100.0), 1) if span else 0.0,
            "pc_wh_est": None if total["pc_wh_est"] is None else round(total["pc_wh_est"], 4),
            "totals": totals, "providers": providers,
            "models": dict(sorted(models.items(), key=lambda kv: (-kv[1]["tokens"], -kv[1]["requests"], kv[0])))}


def _write(path, text):
    """Atomic write that really reaches the disk (fsync): after a blackout there is the old file or the new one, never empty."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class Contatore:
    """Single counter of tokens+energy. record() is O(1), RAM only, never raises: declared usage -> real tokens; otherwise an
    estimate, labelled, with the characters/token ratio calibrated per model on the real samples; errors -> no tokens. The
    thread integrates the W of the GPU (trapezoids; gaps longer than 3 intervals do not count)."""

    SAVE_EVERY = 60.0  # seconds between one save and the next

    def __init__(self, path, power_fn=None):
        self.path = Path(path)  # consumi.json; the days in consumi/YYYY-MM-DD.json (dir)
        self.lock, self._io = threading.Lock(), threading.Lock()
        self._power_fn = power_fn  # () -> W or None; can be injected in the tests
        self._cfg, self._saved = {}, 0.0
        self._thread, self._stop = None, threading.Event()
        self._prev = None          # (t_monotonic, W) of the last valid sample
        self._last_power = None    # current W for the Usage tab
        self._active_until = 0.0   # monotonic: requests in progress -> one sample per second
        self._dirty, self._meta_dirty = set(), False
        self._pending, self._pending_merge = {}, {}  # closed days to write / to add to their file
        self._illeggibile = None   # (name, error) of a file that is there but cannot be read: nothing is saved over it
        self._session = self._new_session()
        self.data = self._load()

    @property
    def dir(self):
        return self.path.with_suffix("")  # it follows path: whoever moves the file (the tests) moves the days too

    @property
    def problem(self):
        """Text for the person, worked out when it is shown: the file is read when the program starts, before the language."""
        return self._illeggibile and t("{file} cannot be read ({error}): the usage is not saved until the next start",
                                       file=self._illeggibile[0], error=self._illeggibile[1])

    @staticmethod
    def _new_session():
        return {"started": time.time(), **_new_total()}

    # ------------------------------------------------ files
    def _read(self, path):
        """JSON of a file; None if it is missing or damaged (set aside as .bad-…). If it stays locked (antivirus, backup)
        after READ_TRIES attempts: self.problem, and from here on no save over data that were not read."""
        error = None
        for _ in range(READ_TRIES):
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return None
            except ValueError:  # damaged JSON or UTF-8
                try:
                    path.replace(path.with_name(f"{path.name}.bad-{int(time.time())}"))
                except OSError:
                    pass
                return None
            except OSError as exc:
                error = exc
                time.sleep(0.2)
        self._illeggibile = path.name, error
        return None

    def _keep_days(self):
        try:
            return min(max(int(self._cfg.get("meter_keep_5m_days") or KEEP_DAYS), 1), KEEP_DAYS_MAX)
        except (TypeError, ValueError):
            return KEEP_DAYS

    def _load(self):
        data = {"version": 2, "since": time.strftime("%Y-%m-%d %H:%M"), "ratios": {}, "days": {}, "buckets": {}}
        saved = self._read(self.path)
        if isinstance(saved, dict):
            if isinstance(saved.get("since"), str):
                data["since"] = saved["since"]
            if isinstance(saved.get("ratios"), dict):
                # a ratio outside RATIO_SANE is dirty (System One's inflated tokens before the correction, e.g. d1-3b 0.44
                # characters per token): it is removed and calibrated again from scratch
                data["ratios"] = {str(m): {s: e for s, e in sides.items() if isinstance(e, dict) and _num(e.get("tokens")) > 0
                                           and RATIO_SANE[0] <= _num(e.get("chars")) / _num(e.get("tokens")) <= RATIO_SANE[1]}
                                  for m, sides in saved["ratios"].items() if isinstance(sides, dict)}
                data["ratios"] = {m: sides for m, sides in data["ratios"].items() if sides}
                self._meta_dirty = self._meta_dirty or data["ratios"].keys() != saved["ratios"].keys() \
                    or any(len(sides) != len(saved["ratios"].get(m) or {}) for m, sides in data["ratios"].items())
            if isinstance(saved.get("days"), dict):
                data["days"] = {str(d): _fix_total(t) for d, t in saved["days"].items()}
            old = saved.get("buckets") if isinstance(saved.get("buckets"), dict) else {}
            for key, bucket in old.items():  # version 1: everything in consumi.json -> daily files at the next save
                fixed = _fix_bucket(key, bucket)
                if fixed:
                    data["buckets"][str(key)] = fixed
                    self._dirty.add(day_of(int(key)))
            self._meta_dirty = self._meta_dirty or bool(old)
        if self.dir.is_dir():
            for f in sorted(self.dir.glob("????-??-??.json")):
                if f.stem in data["days"]:
                    continue  # closed day: the total is in consumi.json, the file is only for the detail
                content = self._read(f)
                buckets = content.get("buckets") if isinstance(content, dict) and isinstance(content.get("buckets"), dict) else {}
                for key, bucket in buckets.items():
                    fixed = _fix_bucket(key, bucket)
                    if fixed and str(key) not in data["buckets"]:
                        data["buckets"][str(key)] = fixed
        self.data = data
        self._close_days(day_of(time.time()))  # days that ended while the program was closed: totals ready right away
        return data

    def _close_days(self, today):
        """Under the lock: the days before today leave the RAM and their total goes into days. The files stay pending for
        save(): to be written (the whole day was in RAM) or added (in RAM only data that arrived later)."""
        closed = {}
        for key in [k for k in self.data["buckets"] if day_of(int(k)) < today]:
            closed.setdefault(day_of(int(key)), {})[key] = self.data["buckets"].pop(key)
        for day, buckets in closed.items():
            total = _new_total()
            for bucket in buckets.values():
                _add_total(total, bucket)
            if day in self.data["days"]:  # day already closed: in RAM only what arrived later, it is added to the file
                _add_total(self.data["days"][day], total)
                merge = self._pending_merge.setdefault(day, {})
                for key, bucket in buckets.items():
                    merge[key] = _merge_bucket(merge[key], bucket) if key in merge else bucket
            else:
                self.data["days"][day] = total
                if day in self._dirty:
                    self._pending[day] = buckets
            self._dirty.discard(day)
            self._meta_dirty = True

    def save(self, force=False):
        """Save: today's file (at most 288 buckets) and, if they changed, the closed days and consumi.json.
        Writes only what changed, outside the lock of the requests."""
        with self.lock:
            if self._illeggibile or (not force and time.monotonic() - self._saved < self.SAVE_EVERY):
                return
            self._saved = time.monotonic()
            self._close_days(day_of(time.time()))
            writes, merges, self._pending, self._pending_merge = self._pending, self._pending_merge, {}, {}
            for day in self._dirty:
                writes[day] = {k: b for k, b in self.data["buckets"].items() if day_of(int(k)) == day}
            folder = self.dir  # the path is decided here, not when the day was closed (the tests move path)
            texts = {folder / f"{d}.json": json.dumps({"buckets": b}) for d, b in writes.items()}
            merges = {folder / f"{d}.json": json.loads(json.dumps(b)) for d, b in merges.items()}
            meta = json.dumps({k: self.data[k] for k in ("version", "since", "ratios", "days")}) if self._meta_dirty else None
            dirty, self._dirty, self._meta_dirty = set(self._dirty), set(), False
            keep = self._keep_days()
        failed = False
        with self._io:
            for path, buckets in merges.items():
                try:
                    old = json.loads(path.read_text(encoding="utf-8")).get("buckets") or {}
                except (OSError, ValueError, AttributeError):
                    old = {}
                old = old if isinstance(old, dict) else {}
                for key, bucket in buckets.items():
                    old[key] = _merge_bucket(_fix_bucket(key, old.get(key)) or _new_bucket(int(key)), bucket)
                texts[path] = json.dumps({"buckets": old})
            for path, text in [*texts.items(), *([(self.path, meta)] if meta else [])]:
                try:
                    _write(path, text)
                except OSError:
                    failed = True
            self._prune(keep)
        if failed:  # disk full or file locked: it tries again at the next round
            with self.lock:
                self._dirty |= dirty
                self._meta_dirty = self._meta_dirty or meta is not None
                self._saved = 0.0

    def _prune(self, keep_days):
        cutoff = day_of(time.time() - keep_days * 86400)
        for f in self.dir.glob("????-??-??.json") if self.dir.is_dir() else ():
            if f.stem < cutoff:
                try:
                    f.unlink()
                except OSError:
                    pass

    def configure(self, cfg):
        if isinstance(cfg, dict):
            self._cfg = cfg

    # ------------------------------------------------ tokens
    def _ratio(self, model, side):
        entry = ((self.data["ratios"].get(model) or {}).get(side) or {})
        if entry.get("tokens"):
            return min(max(entry["chars"] / entry["tokens"], RATIO_RANGE[0]), RATIO_RANGE[1])
        try:
            return float(self._cfg.get("meter_chars_per_token") or 4.0)
        except (TypeError, ValueError):
            return 4.0

    def _calibrate(self, model, side, chars, tokens):
        if chars > 0 and tokens >= MIN_CALIBRATION_TOKENS:
            entry = self.data["ratios"].setdefault(model, {}).setdefault(side, {"chars": 0, "tokens": 0})
            entry["chars"] += chars
            entry["tokens"] += tokens
            self._meta_dirty = True

    def estimate_tokens(self, model, req_chars=0, resp_chars=0, n_images=0):
        """Estimate (in, out): characters/ratio of the model + a flat amount per input image."""
        try:
            forfait = int(self._cfg.get("meter_image_tokens") or 1000)
        except (TypeError, ValueError):
            forfait = 1000
        est_in = round((req_chars or 0) / self._ratio(model, "in")) + forfait * (n_images or 0)
        est_out = round((resp_chars or 0) / self._ratio(model, "out"))
        return int(est_in), int(est_out)

    def ratios(self):
        with self.lock:
            return {m: {s: round(e["chars"] / e["tokens"], 3) for s, e in sides.items() if e.get("tokens")}
                    for m, sides in self.data["ratios"].items()}

    def _bucket(self, ts=None):
        start = bucket_start(ts)
        self._dirty.add(day_of(start))
        return self.data["buckets"].setdefault(str(start), _new_bucket(start))

    @staticmethod
    def _row(bucket, provider, model, kind):
        return bucket["models"].setdefault(f"{provider}|{model}|{kind}", {
            "provider": provider, "model": model, "kind": kind, **dict.fromkeys(COUNTERS, 0)})

    def note_activity(self):
        self._active_until = time.monotonic() + 10

    def record(self, *, provider, model, kind="", usage=None, status=None, error=None,
               req_chars=0, resp_chars=0, n_images=0, now=None):
        """An attempt towards a model. Returns the source of the tokens: 'reported', 'estimated' or 'none'.
        Never raises, never does I/O."""
        try:
            self.note_activity()
            provider, model, kind = str(provider or "?"), str(model or "?"), str(kind or "")
            with self.lock:
                row = self._row(self._bucket(now), provider, model, kind)
                add = dict.fromkeys(COUNTERS, 0)
                add["requests"] = 1
                source = "none"
                if error is not None or (isinstance(status, int) and status >= 400):
                    add["errors"] = 1
                else:
                    tin, tout = normalize_usage(usage)
                    est_in, est_out = self.estimate_tokens(model, req_chars, resp_chars, n_images)
                    if tin is not None or tout is not None:
                        source = "reported"
                        if tin is not None:
                            add["tok_in"] = tin
                            if not n_images:  # the tokens of the images have no characters: the calibration would lie
                                self._calibrate(model, "in", req_chars, tin)
                        else:
                            add["tok_in_est"] = est_in
                        if tout is not None:
                            add["tok_out"] = tout
                            self._calibrate(model, "out", resp_chars, tout)
                        else:
                            add["tok_out_est"] = est_out
                    elif est_in or est_out:
                        source = "estimated"
                        add["tok_in_est"], add["tok_out_est"] = est_in, est_out
                    else:
                        add["req_no_usage"] = 1
                for field, value in add.items():
                    row[field] += value
                _add_models(self._session["models"], [{"provider": provider, "model": model, "kind": kind, **add}])
                return source
        except Exception:  # noqa: BLE001 - the counter must never break an answer
            return "none"

    # ------------------------------------------------ energy
    def _pc_est(self, bucket):
        """Wh of the "whole PC", ESTIMATED: (GPU + fixed share in W over the sampled hours) / efficiency of the power supply *
        calibration factor. None until meter_pc_extra_w is set."""
        if bucket.get("gpu_wh") is None:
            return None
        try:
            extra = float(self._cfg.get("meter_pc_extra_w") or 0)
            eff = float(self._cfg.get("meter_pc_efficiency") or 0.9) or 0.9
            factor = float(self._cfg.get("meter_pc_factor") or 1.0)
        except (TypeError, ValueError):
            return None
        if extra <= 0:
            return None
        return (bucket["gpu_wh"] + extra * (bucket.get("sampled_s") or 0) / 3600.0) / eff * factor

    def add_power_sample(self, watts, t_mono=None, now=None, interval_s=None, source=None):
        """A sample of GPU power: trapezoid integral over the current bucket. Gaps longer than 3 intervals (suspension, block)
        are not integrated: sampled_s leaves them out and the coverage stays honest.
        watts None: no sample, it starts again from the next one."""
        if watts is None:
            self._last_power, self._prev = None, None
            return 0.0
        t = time.monotonic() if t_mono is None else t_mono
        try:
            interval = float(interval_s or self._cfg.get("meter_sample_s") or 2)
        except (TypeError, ValueError):
            interval = 2.0
        added = 0.0
        with self.lock:
            self._last_power = float(watts)
            bucket = self._bucket(now)
            bucket["gpu_samples"] += 1
            bucket["gpu_source"] = source or bucket["gpu_source"] or "nvidia-smi power.draw.average"
            bucket["gpu_w_max"] = max(bucket["gpu_w_max"] or 0.0, float(watts))
            if self._prev is not None:
                prev_t, prev_w = self._prev
                dt = t - prev_t
                if 0 < dt <= 3 * interval:
                    added = (prev_w + float(watts)) / 2.0 * dt / 3600.0
                    bucket["gpu_wh"] = (bucket["gpu_wh"] or 0.0) + added
                    bucket["sampled_s"] += dt
                    self._session["gpu_wh"] = (self._session["gpu_wh"] or 0.0) + added
                    self._session["sampled_s"] += dt
            self._prev = (t, float(watts))
            if bucket["gpu_wh"] is not None and bucket["sampled_s"] > 0:
                bucket["gpu_w_avg"] = bucket["gpu_wh"] * 3600.0 / bucket["sampled_s"]
            bucket["pc_wh_est"] = self._pc_est(bucket)
        return added

    def ensure_started(self, cfg=None):
        """Starts the thread (never at import: tests and CLI do not pay for it). It always saves; it reads the GPU only with
        meter_enabled (default yes)."""
        self.configure(cfg)
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._sample_loop, name="contatore-consumi", daemon=True)
        self._thread.start()

    def gpu_memory(self):
        """(MiB in use, MiB in all) of the GPU, None if the sensor does not say it."""
        nvml = getattr(self._power_fn, "nvml", None)
        return nvml.memory() if nvml else None

    def _sample_loop(self):
        power, waited, misses = self._power_fn, 0.0, 0
        while not self._stop.is_set():
            try:
                base = max(float(self._cfg.get("meter_sample_s") or 2), 0.5)
            except (TypeError, ValueError):
                base = 2.0
            interval = 1.0 if time.monotonic() < self._active_until else base
            enabled = self._cfg.get("meter_enabled") is not False and power is not None
            watts = None
            try:
                if enabled:
                    watts = power()
                    # threshold of the gap: the wait just made, not the next one (from idle to activity no stretch is lost)
                    self.add_power_sample(watts, interval_s=max(interval, waited), source=getattr(power, "source", None))
                self.save()
            except Exception:  # noqa: BLE001 - the thread must not die because of a sample or a file
                self._prev = None
            misses = 0 if watts is not None else misses + 1
            # without a sensor (or with the measurement off) waking up for the saves is enough
            waited = interval if enabled and misses < 3 else NO_SENSOR_WAIT / 2
            self._stop.wait(waited)

    def close(self):
        self._stop.set()
        self.save(force=True)

    # ------------------------------------------------ reading
    def recent_rows(self, limit=12):
        """Last rows per bucket+model (for the Usage table), from the most recent."""
        with self.lock:
            starts = sorted((int(k) for k in self.data["buckets"]), reverse=True)
            rows = []
            for start in starts:
                for row in self.data["buckets"][str(start)]["models"].values():
                    rows.append({"bucket_start": start,
                                 "ora": time.strftime("%d/%m %H:%M", time.localtime(start)),  # it: stored value
                                 **row, "fonte": _source(row)})
                if len(rows) >= limit:
                    break
            return rows[:limit]

    def summary(self, cfg=None, now=None):
        """Totals of today, of the month, since ever and of the session: per provider and per model, real and estimated tokens
        apart, GPU energy with the coverage of the sensor."""
        self.configure(cfg)
        now = time.time() if now is None else now
        today = day_of(now)
        with self.lock:
            open_days = {}
            for key, bucket in self.data["buckets"].items():
                total = open_days.setdefault(day_of(int(key)), _new_total())
                _add_total(total, {**bucket, "pc_wh_est": self._pc_est(bucket)})
            day_total = open_days.get(today) or _new_total()
            month, ever = _new_total(), _new_total()
            for day, total in [*self.data["days"].items(), *open_days.items()]:
                _add_total(ever, total)
                if day[:7] == today[:7]:
                    _add_total(month, total)
            session = json.loads(json.dumps(self._session))
            power_w, since = self._last_power, self.data.get("since")
        elapsed = max(now - session["started"], 0.0)
        source = getattr(self._power_fn, "source", None)
        return {"power_w": power_w, "sensor": source, "since": since, "problem": self.problem,
                "today": _view(day_total), "month": _view(month), "all": _view(ever),
                "session": {**_view(session, span_s=elapsed), "started": time.strftime("%H:%M", time.localtime(session["started"])),
                            "started_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(session["started"]))},
                "last_buckets": self.recent_rows(12), "ratios": self.ratios()}

    def reset(self):
        """Resets everything: buckets, totals of the days, daily files and session (the calibration stays)."""
        with self.lock:
            self.data["buckets"], self.data["days"] = {}, {}
            self.data["since"] = time.strftime("%Y-%m-%d %H:%M")
            self._session = self._new_session()
            self._prev, self._dirty, self._meta_dirty = None, set(), True
            self._pending, self._pending_merge = {}, {}
        with self._io:
            for f in self.dir.glob("????-??-??.json") if self.dir.is_dir() else ():
                try:
                    f.unlink()
                except OSError:
                    pass
        self.save(force=True)


def record_call(contatore, provider, model, kind, usage=None, status=None, error=None, req=None, resp=None, cfg=None):
    """One-line adapter for the paths of the program: characters and images for the estimate, if needed, then record().
    Never raises."""
    try:
        if cfg is not None:
            contatore.configure(cfg)
        if provider == "lmstudio" and kind == "decision":
            usage = usage_reale(usage, req)  # already corrected by whoever read the answer: it stays as it is
        return contatore.record(provider=provider, model=model, kind=kind, usage=usage, status=status, error=error,
                                req_chars=req_chars(req), resp_chars=resp_chars(resp), n_images=count_images(req))
    except Exception:  # noqa: BLE001
        return "none"
