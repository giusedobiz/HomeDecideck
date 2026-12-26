// System area 🔒: the calibration of the decision models (ottimizza/taratura.py in the program). Below the notice of the
// area a table with the loaded decision models and their cost profile: how much reading the text and every question costs,
// whether several calls together pay, the cache, up to where the questions fit together in the context, and the verdict (can
// splitting the questions pay?). “Calibrate now” measures the profile with LM Studio idle (10-25 s); with no decision model
// loaded “Load span-02 and calibrate”. The calibration also starts by itself when a loaded model has no valid profile.
let taraturaBusy = false;

function taraturaBox() {
  let box = $("taratura");
  if (!box) {
    box = el("section", "taratura");
    box.id = "taratura";
    box.setAttribute("aria-labelledby", "taratura-title");
    ($("area-lock-note") || $("areas")).after(box);
  }
  return box;
}

function showTaratura(locked) {
  const box = taraturaBox();
  box.hidden = !locked;
  if (locked && !taraturaBusy) loadTaratura();
}

async function loadTaratura() {
  try {
    renderTaratura(await e2eJson("GET", "/lmsnet/taratura"));
  } catch (e) {
    renderTaratura(null, e.message);
  }
}

const taraturaMs = (ms) => ms == null ? "—" : `${decimal(ms, ms < 10 ? 1 : 0)} ms`;

function taraturaCells(p) {
  const par = p.parallelo || {}, cap = p.capienza || {};
  const insieme = par.k > 1 ? t("{n} together: {x}×", { n: par.k, x: decimal(par.efficienza, 2) }) : "—";
  const cache = p.cache == null ? "—" : p.cache <= 0.5 ? `${portName("sì")} (${decimal(p.cache, 2)})` : "no";
  const domande = cap.ko ? t("up to ~{n} tokens (beyond ~{over} one at a time)", { n: fullNumber(Math.round(cap.ok || 0)), over: fullNumber(Math.round(cap.ko)) })
                         : t("up to the context");
  return [t("{time} every 1,000 tokens", { time: taraturaMs(p.lettura_ms_1k) }), taraturaMs(p.domanda_ms), insieme, cache, domande];
}

function renderTaratura(data, error) {
  const box = taraturaBox();
  box.replaceChildren();
  const head = el("div", "taratura-head");
  const title = el("h2", null, t("Calibration of the decision models"));
  title.id = "taratura-title";
  head.append(title, el("p", "taratura-hint",
    t("The program measures once the cost profile of every loaded decision model, with LM Studio idle, and uses it " +
      "to decide without trying every module: if splitting the questions cannot be faster, the modules go in one call " +
      "at once; if several questions together do not fit in the context, they go one at a time without errors.")));
  box.append(head);
  if (error) { box.append(el("p", "taratura-msg error", t("Calibration not available: {error}", { error }))); return; }
  if (!data?.attiva) {
    box.append(el("p", "taratura-msg", t("The HomeDecideck program on the PC does the calibration: here you see the profiles.")));
  }
  const profili = Object.fromEntries((data?.profili || []).map((p) => [p.modello, p]));
  const modelli = data?.modelli || [];
  const nomi = [...new Set([...modelli.map((m) => m.modello), ...Object.keys(profili)])];
  if (!nomi.length) {
    const p = el("p", "taratura-msg", t("No decision model loaded in LM Studio."));
    box.append(p);
    if (data?.attiva) {
      const b = el("button", null, t("Load {model} and calibrate", { model: data.predefinito || "span-02" }));
      b.type = "button";
      b.id = "taratura-carica";
      b.addEventListener("click", () => taraOra(null, true));
      box.append(b);
    }
    return;
  }
  const wrap = el("div", "taratura-scroll");
  const table = el("table", "taratura-table");
  const thead = el("thead"), hr = el("tr");
  for (const h of [t("Model"), t("State"), t("Reading"), t("Per question"), t("Together"), t("Cache"), t("Several questions together"), t("Splitting"), ""])
    hr.append(el("th", null, h));
  thead.append(hr);
  const tbody = el("tbody");
  for (const nome of nomi) {
    const m = modelli.find((x) => x.modello === nome), p = profili[nome];
    const tr = el("tr");
    tr.dataset.model = nome;
    tr.append(el("td", "taratura-model", nome));
    const stato = !m ? t("not loaded") : m.valido ? t("calibrated on {date}", { date: `${p.quando.slice(8, 10)}/${p.quando.slice(5, 7)} ${p.quando.slice(11, 16)}` })
                : p ? t("to do again (loaded in another way)") : t("to calibrate");
    tr.append(el("td", m?.valido ? "ok" : "", stato));
    for (const c of p ? taraturaCells(p) : ["—", "—", "—", "—", "—"]) tr.append(el("td", "num", c));
    const verdetto = el("td", "taratura-verdetto", p ? (p.verdetto?.dividere ? t("it can pay") : t("never")) : "—");
    if (p?.verdetto?.motivo) verdetto.title = p.verdetto.motivo;
    tr.append(verdetto);
    const azione = el("td");
    if (m && data?.attiva) {
      const b = el("button", "quiet", t("Calibrate now"));
      b.type = "button";
      b.disabled = taraturaBusy || data.stato?.in_corso === nome;
      b.addEventListener("click", () => taraOra(nome, false));
      azione.append(b);
    }
    tr.append(azione);
    tbody.append(tr);
  }
  table.append(thead, tbody);
  wrap.append(table);
  box.append(wrap);
  const msg = el("p", "taratura-msg");
  msg.id = "taratura-msg";
  msg.setAttribute("role", "status");
  if (data?.stato?.in_corso) msg.textContent = t("Calibration of {model} in progress…", { model: data.stato.in_corso });
  else if (data?.stato?.errore) msg.textContent = t("Last calibration of {model} stopped: {reason}.", { model: data.stato.errore.modello, reason: data.stato.errore.motivo });
  else msg.textContent = data?.auto === false ? t("Automatic calibration turned off (config: taratura_auto).") :
                         t("It also starts by itself when a loaded decision model has no profile and LM Studio has been idle for 20 s.");
  box.append(msg);
}

async function taraOra(model, carica) {
  if (taraturaBusy) return;
  taraturaBusy = true;
  taraturaButtons(true);
  const say = (text, isError = false) => {
    const m = $("taratura-msg") || taraturaBox().appendChild(el("p", "taratura-msg"));
    m.id = "taratura-msg";
    m.textContent = text;
    m.classList.toggle("error", isError);
  };
  let totale = 0, fine = null;
  try {
    await e2eStream("POST", "/lmsnet/taratura/ora", { model, carica }, (ev) => {
      if (ev.event === "carico") say(t("Loading {model} in LM Studio…", { model: ev.model }));
      else if (ev.event === "start") { totale = ev.totale || 0; say(t("Calibration of {model}: starting…", { model: ev.model })); }
      else if (ev.event === "passo") say(t("Calibration: {name} ({time}), test {n}", { name: ev.nome, time: taraturaMs(ev.ms), n: ev.fatte }) + (totale ? t(" of about {n}", { n: totale }) : "") + "…");
      else if (ev.event === "done") fine = ev.profilo;
      else if (ev.event === "error") throw new Error(ev.message);
    });
    taraturaBusy = false;
    await loadTaratura();
    if (fine) say(t("Calibration of {model} done in {s} s: {verdict}.", { model: fine.modello, s: decimal((fine.durata_ms || 0) / 1000, 1), verdict: fine.verdetto?.motivo || "" }));
  } catch (e) {
    taraturaBusy = false;
    await loadTaratura();
    say(e.message, true);
  } finally {
    taraturaBusy = false;
    taraturaButtons(false);
  }
}

function taraturaButtons(on) {
  for (const b of taraturaBox().querySelectorAll("button")) b.disabled = on;
}
