// ---------- the microphone of this page for the Speech and Call blocks (Microphone section of Run). With one of these
// blocks the main button of Run becomes “Talk” (Speech) or “Call” (Call): it opens a session on the PC, takes the
// microphone (the browser asks for permission), sends the audio in pieces of ~250 ms (PCM 16 bit, 16 kHz, encrypted like
// everything else) and starts the flow with that session; the text appears while you talk. Speech stops with Stop, after
// the silence chosen in the block or at the maximum length. Call goes in a loop: every pause closes your turn, the flow
// replies and the reply is read aloud (speech synthesis of the browser); while it talks the microphone sends silence (no
// echo); it ends with Hang up. The microphone works only in a secure context: https (tunnel) or this PC (127.0.0.1).
let flowVoce = null;  // {sessione, chiamata, stream, ctx, invio, buffer, chiuso, finita, dette, parla}

// the block that listens to the microphone: Call always, Speech only without a file on the audio input (wire or value)
const flowNodoMicrofono = () => flowDraft?.nodes.find((n) => TOOLS[n.type]?.usaMicrofono && (TOOLS[n.type].chiamata
  || (!flowDraft.links.some((l) => l.to === n.id && l.input === "audio") && !String(n.values?.audio ?? "").trim()))) || null;
const flowUsaVoce = () => Boolean(flowNodoMicrofono());
const flowVoceRichiesta = () => (flowVoce?.sessione ? { voce: flowVoce.sessione } : {});
const VOCE_PEZZO = 4000;  // samples at 16 kHz: 250 ms
let voceInApertura = false;  // the model is loading (the first time a few seconds): no double click

function renderFlowVoce() {
  const box = $("run-voce");
  if (!box) return;
  const nodo = flowNodoMicrofono(), chiamata = Boolean(nodo && TOOLS[nodo.type]?.chiamata);
  box.hidden = !nodo;
  if (!flowRunning) {  // the two buttons of Run (below the canvas and at the top) say what they do
    $("flow-run").textContent = !nodo ? t("Run the flow") : chiamata ? t("Call##button") : t("Talk");
    $("flow-run-top").textContent = !nodo ? t("Run") : chiamata ? t("Call##button") : t("Talk");
  }
  $("f-voce-ferma").textContent = chiamata ? t("Hang up") : t("Stop");
  $("f-voce-ferma").hidden = !flowVoce || flowVoce.finita;
  $("f-voce-turni").hidden = !chiamata;
  if (nodo && !flowVoce && !voceInApertura) {  // before starting: what happens when the button is pressed
    const chi = nodo.body_flow ? t("“{text}”", { text: nodo.body_flow }) : t("the flow chosen in the block");
    $("f-voce-nota").textContent = chiamata
      ? t("Press Call and talk: at every pause {flow} replies and the reply is read aloud. Hang up to finish.", { flow: chi })
      : t("Press Talk and dictate: it stops after {s} s of silence or with Stop.", { s: nodo.silenzio_s ?? 3 });
  }
}

function flowEseguiOParla() {
  // the main button of Run: with a block that listens it opens the microphone, otherwise it runs
  return flowNodoMicrofono() ? voceParla() : runFlowManual();
}

function voceBase64(int16) {
  const bytes = new Uint8Array(int16.buffer, int16.byteOffset, int16.byteLength);
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

function voceA16k(dati, freq) {
  // from any rate to 16 kHz (average of the samples of every interval); 16 kHz stays as it is
  if (freq === 16000) return dati;
  const passo = freq / 16000, n = Math.floor(dati.length / passo), out = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * passo), b = Math.min(dati.length, Math.floor((i + 1) * passo));
    let somma = 0;
    for (let j = a; j < b; j++) somma += dati[j];
    out[i] = somma / Math.max(1, b - a);
  }
  return out;
}

function voceDici(v, testo) {
  // the reply aloud (synthesis of the browser, in the language of the page if there is a voice); without synthesis it is only written
  if (!testo || typeof speechSynthesis === "undefined" || typeof SpeechSynthesisUtterance === "undefined") return;
  const u = new SpeechSynthesisUtterance(testo);
  u.lang = LOCALE;
  const voice = speechSynthesis.getVoices().find((x) => x.lang.toLowerCase().startsWith(language));
  if (voice) u.voice = voice;
  v.parla += 1;
  let fatto = false;
  const finito = () => {  // only once; the 300 ms at the end avoid the echo of the last syllable
    if (fatto) return;
    fatto = true;
    setTimeout(() => { v.parla = Math.max(0, v.parla - 1); }, 300);
  };
  u.onend = finito;
  u.onerror = finito;
  setTimeout(finito, 2000 + testo.length * 90);  // if the browser does not report the end (it happens) the microphone starts again
  try { speechSynthesis.speak(u); } catch (e) { finito(); }
}

function voceTurni(v, stato) {
  // Call: the conversation (your turns and the replies) and the new replies read aloud
  const risposte = stato.risposte || [], turni = stato.turni || [];
  const box = $("f-voce-turni");
  box.textContent = "";
  const saluto = risposte.find((r) => r.numero === 0);
  if (saluto) box.append(el("p", "voce-risposta", saluto.testo));
  turni.forEach((turno, i) => {
    box.append(el("p", "voce-tu", turno));
    const r = risposte.find((x) => x.numero === i + 1);
    if (r) box.append(el("p", "voce-risposta", r.testo));
  });
  box.scrollTop = box.scrollHeight;
  for (const r of risposte.slice(v.dette)) voceDici(v, r.testo);
  v.dette = Math.max(v.dette, risposte.length);
}

function voceMostra(stato) {
  if (!stato) return;
  const v = flowVoce;
  $("f-voce-testo").textContent = v?.chiamata ? "" : (stato.testo || "…");
  if (v?.chiamata && stato.sessione === v.sessione) voceTurni(v, stato);
  $("f-voce-nota").textContent = stato.finita ? t("finished ({reason}), {s} s", { reason: portName(stato.motivo || "ferma"), s: decimal(stato.secondi) }) :  // it: stored value
    stato.motivo ? t("closing ({reason})…", { reason: portName(stato.motivo) }) : `${decimal(stato.secondi)} s`;
  if (stato.errore) setStatus(t("Speech: {error}", { error: stato.errore }), true);
}

function voceManda(campioni) {
  const v = flowVoce;
  if (!v || v.chiuso) return;
  const int16 = new Int16Array(campioni.length);
  if (!v.parla) {  // while the page talks it sends silence: the model does not transcribe the reply
    for (let i = 0; i < campioni.length; i++) int16[i] = Math.max(-32768, Math.min(32767, Math.round(campioni[i] * 32767)));
  }
  v.invio = v.invio.then(() => e2eJson("POST", "/lmsnet/voce/audio", { sessione: v.sessione, pcm: voceBase64(int16) }))
    .then((stato) => { voceMostra(stato); if (stato?.motivo) voceChiudiMicrofono(); })
    .catch((e) => { setStatus(t("Microphone: {error}", { error: e.message }), true); voceChiudiMicrofono(); });
}

function voceChiudiMicrofono() {
  const v = flowVoce;
  if (!v || v.chiuso) return;
  v.chiuso = true;
  try { v.nodo?.disconnect(); v.sorgente?.disconnect(); } catch (e) { /* already disconnected */ }
  v.stream?.getTracks().forEach((track) => track.stop());
  v.ctx?.close().catch(() => {});
  $("f-voce-livello").style.width = "0";
  renderFlowVoce();
}

async function voceFerma() {
  const v = flowVoce;
  if (!v) return;
  if (v.buffer.length) voceManda(v.buffer.splice(0));
  voceChiudiMicrofono();
  try { voceMostra(await v.invio.then(() => e2eJson("POST", "/lmsnet/voce/fine", { sessione: v.sessione }))); }
  catch (e) { setStatus(t("Microphone: {error}", { error: e.message }), true); }
}

async function voceParla() {
  if (flowRunning || flowVoce || voceInApertura) return;
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    return setStatus(t("The microphone works only with the page in https (tunnel) or on this PC (127.0.0.1)."), true);
  }
  const nodo = flowNodoMicrofono() || {}, chiamata = Boolean(TOOLS[nodo.type]?.chiamata);
  $("f-voce-testo").textContent = "";
  $("f-voce-turni").textContent = "";
  $("f-voce-nota").textContent = t("loading the model on the PC (the first time a few seconds)…");
  let stato;
  voceInApertura = true;
  $("flow-run").disabled = true;
  try {
    stato = await e2eJson("POST", "/lmsnet/voce/apri", chiamata
      ? { pausa_s: nodo.pausa_s ?? 1.2, silenzio_s: nodo.silenzio_s ?? 60, durata_max: nodo.durata_max ?? 600 }
      : { silenzio_s: nodo.silenzio_s ?? 3, durata_max: nodo.durata_max ?? 120 });
  } catch (e) {
    $("f-voce-nota").textContent = "";
    return setStatus(t("Microphone: {error}", { error: e.message }), true);
  } finally {
    voceInApertura = false;
    renderFlowCheck();  // the button goes back to what the check says (disabled if the flow has errors)
  }
  const v = flowVoce = { sessione: stato.sessione, chiamata, invio: Promise.resolve(), buffer: [], chiuso: false,
                         finita: false, dette: 0, parla: 0 };
  try {
    v.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
  } catch (e) {
    flowVoce = null;
    renderFlowVoce();
    e2eJson("POST", "/lmsnet/voce/fine", { sessione: v.sessione }).catch(() => {});
    $("f-voce-nota").textContent = "";
    return setStatus(t("Microphone not available or permission denied."), true);
  }
  v.ctx = new AudioContext({ sampleRate: 16000 });  // if the browser does not respect it, voceA16k resamples
  v.sorgente = v.ctx.createMediaStreamSource(v.stream);
  v.nodo = v.ctx.createScriptProcessor(4096, 1, 1);
  v.nodo.onaudioprocess = (ev) => {
    if (v.chiuso) return;
    const dati = voceA16k(ev.inputBuffer.getChannelData(0), v.ctx.sampleRate);
    let energia = 0;
    for (const x of dati) { v.buffer.push(x); energia += x * x; }
    $("f-voce-livello").style.width = v.parla ? "0" : `${Math.min(100, Math.sqrt(energia / Math.max(1, dati.length)) * 400)}%`;
    if (v.buffer.length >= VOCE_PEZZO) voceManda(v.buffer.splice(0));
  };
  v.sorgente.connect(v.nodo);
  v.nodo.connect(v.ctx.destination);
  $("f-voce-nota").textContent = chiamata ? t("on the call: talk, then pause…") : t("talk…");
  renderFlowVoce();
  try {
    await runFlowManual();  // the flow starts with the session (flowVoceRichiesta) and waits for the sentences or the turns
  } finally {
    v.finita = true;
    voceChiudiMicrofono();
    // the flow is finished (even with an error before listening): the session on the PC is closed; in a call the last
    // state also brings the last reply, to read aloud
    v.invio.then(() => e2eJson("POST", "/lmsnet/voce/fine", { sessione: v.sessione }))
      .then((st) => { if (v.chiamata && st) voceTurni(v, st); }).catch(() => {});
    flowVoce = null;
    renderFlowVoce();
  }
}

$("f-voce-ferma")?.addEventListener("click", voceFerma);
