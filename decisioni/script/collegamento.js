// ---------- connection and models
async function connect() {
  server = ($("server").value.trim() || location.origin).replace(/\/+$/, "");
  if (!/^https?:\/\//.test(server)) return setStatus(t("Write the full public address, starting with https://."), true);
  if (!$("password").value) return setStatus(t("Write the encryption password."), true);
  $("connect").disabled = true;
  try {
    setStatus(t("Connecting..."));
    let info;
    try {
      info = await (await fetch(server + "/e2e/info", { headers: SKIP_INTERSTITIAL })).json();
    } catch {
      throw new Error(t("No answer from this address. Check that public access is started in the program."));
    }
    setStatus(NATIVE_CRYPTO ? t("Computing the key from the password...")
                            : t("Computing the key from the password: from this address it takes a few seconds..."));
    key = await deriveKey($("password").value, info);
    await loadModels();
    try { await loadAreas(); } catch { currentArea = "generale"; }  // it: area id. An older program: only General
    await refreshTemplates();
    try { localStorage.setItem("lmsnet-server", server); } catch {}
    $("password").value = "";
    $("login").hidden = true;
    $("views").hidden = false; $("logout").hidden = false; $("areas").hidden = !areasList.length;
    $("badge").classList.add("on"); $("badge-text").textContent = t("end-to-end encrypted");
    showView("work");
    if (!$("questions").children.length) loadExample();
  } catch (e) {
    key = null;
    setStatus(e.message, true);
  } finally {
    $("connect").disabled = false;
  }
}

// the same model downloaded in more versions (e.g. F16 and Q8_0) has one name only in LM Studio: here the version is added
function distinguiVersioni(lista) {
  const versioni = {};
  for (const m of lista) (versioni[m.name] ||= new Set()).add(m.versione);
  return lista.map(({ versione, ...m }) => versioni[m.name].size > 1 && versione ? { ...m, name: `${m.name} ${versione}` } : { ...m });
}
async function loadModels() {
  const data = await e2eJson("GET", "/api/v1/models");
  models = []; llms = [];
  for (const m of data.models || []) {
    if (m.type === "llm") {  // LLMs: for the LLM blocks of the flows (those of Inception too, in the cloud)
      const inst = (m.loaded_instances || [])[0];
      llms.push({ id: inst ? inst.id : m.key, name: m.display_name || m.key, loaded: !!inst, provider: m.provider || "lmstudio",
                  versione: m.quantization?.name });
      continue;
    }
    if (m.type !== "decision") continue;
    const instances = m.loaded_instances || [];
    const base = { name: m.display_name || m.key, kind: m.decision_type, vision: !!m.has_vision_adapter,
                   provider: m.provider || "lmstudio", maxContext: m.max_context_length || null, versione: m.quantization?.name };
    if (instances.length) for (const inst of instances) {
      models.push({ ...base, id: inst.id, loaded: true, parallel: inst.config?.parallel, context: inst.config?.context_length });
    }
    else models.push({ ...base, id: m.key, loaded: false });
  }
  models = distinguiVersioni(models); llms = distinguiVersioni(llms);
  models.sort((a, b) => Number(b.loaded) - Number(a.loaded));  // the ones already in memory first
  const select = $("model"), keepRun = select.value;
  select.textContent = "";
  for (const m of models) select.add(new Option(m.loaded ? m.name : t("{name} (to load)", { name: m.name }), m.id));
  if (models.some((m) => m.id === keepRun)) select.value = keepRun;
  const tplModel = $("tpl-model"), keep = tplModel.value;
  tplModel.textContent = "";
  tplModel.add(new Option(t("the first loaded one"), ""));
  for (const m of models) tplModel.add(new Option(m.id, m.id));
  // the model of the open module stays even if it is not in the list now: Save module must not erase it
  if (keep && !models.some((m) => m.id === keep)) tplModel.add(new Option(t("{name} (not loaded)", { name: keep }), keep));
  tplModel.value = keep;
  try { modelProfiles = await e2eJson("GET", "/lmsnet/model_settings"); } catch { modelProfiles = null; }  // older version
  modulePlanKey = "";  // models loaded or unloaded: the memory (measured or estimated) must be computed again
  showModelInfo();
  if (!models.length) setStatus(t("No decision model: download one from the LM Studio app on the PC, or enter the Inception key " +
                                  "in the program (Inception tab)."), true);
  renderDocs();
  refreshUsage();
}

// ---------- model settings: parallel requests and context (the rest is changed in the program on the PC)
let modelProfiles = null;
function renderModelSettings() {
  const m = models.find((x) => x.id === $("model").value);
  $("model-settings").hidden = !modelProfiles || !m;
  if (!modelProfiles || !m) return;
  const cloud = m.provider !== "lmstudio", limits = modelProfiles.limits || {};
  const saved = (cloud ? modelProfiles.cloud?.[m.provider] ?? (m.provider === "inception" ? modelProfiles.inception : {})
                       : modelProfiles.profiles?.[m.id]) || {};
  const parallel = $("ms-parallel"), context = $("ms-context");
  parallel.max = cloud ? limits.cloud_parallel ?? limits.inception_parallel : limits.parallel;
  parallel.value = saved.parallel ?? "";
  parallel.placeholder = m.parallel ? `auto (${m.parallel})` : "auto";
  context.disabled = cloud;
  context.min = limits.context_min || 256;
  context.max = m.maxContext || "";
  context.value = cloud ? "" : saved.context ?? "";
  context.placeholder = cloud ? (m.provider === "inception" ? t("chosen by Inception") : t("chosen by the provider"))
                              : m.context ? `auto (${m.context})` : "auto";
  $("ms-note").textContent = cloud
    ? m.provider === "inception"
      ? t("Rows of a CSV sent together to Inception (from 1 to {max}; Inception accepts 1000 a minute). Inception manages " +
          "the context.", { max: limits.inception_parallel })
      : t("Rows of a CSV sent together to the cloud provider (from 1 to {max}). The provider manages the context.",
          { max: limits.cloud_parallel ?? limits.inception_parallel })
    : (m.loaded ? tn("In memory with {n} parallel request and a context of {context}. Apply loads the model on the PC again: a " +
                     "few seconds, meanwhile the evaluations wait.",
                     "In memory with {n} parallel requests and a context of {context}. Apply loads the model on the PC again: a " +
                     "few seconds, meanwhile the evaluations wait.", m.parallel ?? "?", { context: fullNumber(m.context) })
                : t("It is not in memory: the settings apply from the next load.")) +
      (m.maxContext ? t(" Largest context {n}.", { n: fullNumber(m.maxContext) }) : "") +
      t(" Empty = automatic (recommended): the PC chooses the fastest values for this model and its GPU, without losing " +
        "precision. GPU, unloading and advanced options are changed in the program on the PC.");
}
async function applyModelSettings() {
  const m = models.find((x) => x.id === $("model").value);
  if (!m || $("ms-apply").disabled) return;  // Enter in the fields while the model loads again: it is not sent twice
  const body = { model: m.id, parallel: $("ms-parallel").value.trim() };
  if (m.provider === "lmstudio") body.context = $("ms-context").value.trim();
  $("ms-apply").disabled = true;
  try {
    const result = await e2eJson("POST", "/lmsnet/model_settings", body);
    if (!result.reloading) {
      await loadModels();
      return setStatus(m.provider !== "lmstudio" ? t("Settings saved on the PC.")
                                                  : t("Settings saved on the PC: they apply from the next load."));
    }
    setStatus(t("Loading {name} on the PC again with the new settings...", { name: m.name }));
    $("node-model").classList.add("thinking");
    await waitReload(m.id, result.settings || {});
    setStatus(tn("{name} loaded again: {n} parallel request.", "{name} loaded again: {n} parallel requests.",
                 models.find((x) => x.id === m.id)?.parallel ?? "?", { name: m.name }));
  } catch (e) {
    setStatus(e.message, true);
  } finally {
    $("ms-apply").disabled = false;
    $("node-model").classList.remove("thinking");
  }
}
async function waitReload(id, settings) {
  // the PC unloads the model and loads it again: wait until it is back in memory with the values asked for (5 minutes at
  // most). With LM Studio's values there is no number to recognize: seeing it disappear and come back is enough (or 20 seconds)
  const explicit = Boolean(settings.parallel || settings.context);
  let gone = false;
  for (let i = 1; i <= 150; i++) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    try { await loadModels(); } catch { continue; }
    const m = models.find((x) => x.id === id);
    if (!m?.loaded) { gone = true; continue; }
    const matches = (!settings.parallel || m.parallel === Number(settings.parallel)) &&
                    (!settings.context || m.context === Number(settings.context));
    if (matches && (explicit || gone || i >= 10)) return;
  }
  throw new Error(t("The model is not back in memory yet: look at the activity in the program on the PC."));
}
function showModelInfo() {
  const m = models.find((x) => x.id === $("model").value);
  $("model-info").textContent = !m ? t("No decision model downloaded.")
    : m.provider === "inception"
      ? t("Inception, in the cloud: with vision, it evaluates every question on its own. It uses the API key saved in the program " +
          "on the PC (it never gets here) and consumes tokens of your credit: the usage is at the top.")
    : m.provider !== "lmstudio"
      ? t("Cloud provider: it evaluates in the cloud, without using the GPU of the PC. It uses the API key saved in the program " +
          "on the PC (it never gets here); texts and images to evaluate leave the PC towards the provider.")
    : `${m.kind || "decision"}${m.vision ? t(", with vision") : t(", without vision")}. ` +
      (m.kind === "clef" ? t("It evaluates all the questions together.") : t("It evaluates every question on its own.")) +
      (m.loaded ? (m.parallel > 1 ? t(" It evaluates up to {n} requests together.", { n: m.parallel }) : "")
                : t(" It is not in memory: it loads by itself at the first evaluation; the others stay loaded if the GPU memory " +
                    "is enough."));
  renderModelSettings();
  refreshModulePlan();
  if (typeof renderSpeed === "function") renderSpeed();  // the speed plan depends on parallel requests and context
  if (typeof renderShorten === "function") renderShorten();  // the LLM menu of the shorter prompt
}
// ---------- tokens used with Inception: the program on the PC counts them from the responses (Inception gives the API no balance)
let usageOn = false, usageTimer = 0, usageLast = 0;
const fullNumber = (n) => (n || 0).toLocaleString(LOCALE);
const shortNumber = (n) => (n || 0).toLocaleString(language === "it" ? LOCALE : "en-US",  // en-GB writes "1.2m"
                                                   { notation: "compact", maximumFractionDigits: 1 });
async function refreshUsage() {
  usageLast = Date.now();
  let u = null;
  try { u = (await e2eJson("GET", "/lmsnet/usage")).inception; } catch {}  // program on the PC of an older version
  usageOn = !!(key && u && (u.configured || u.used_tokens));
  $("usage").hidden = !usageOn;
  if (!usageOn) return;
  const rest = u.remaining_tokens, credit = u.credit_tokens, share = credit ? rest / credit : null;
  $("usage-text").textContent = u.exhausted ? t("Inception: credit used up")
    : rest != null ? t("Inception: {n} tokens used, {rest} left", { n: shortNumber(u.used_tokens), rest: shortNumber(rest) })
                   : t("Inception: {n} tokens used", { n: shortNumber(u.used_tokens) });
  $("usage-fill").style.width = u.exhausted || share == null ? "0" : `${Math.max(0, Math.min(100, share * 100))}%`;
  $("usage").classList.toggle("bad", !!u.exhausted || rest === 0);
  $("usage").classList.toggle("low", !u.exhausted && share != null && share > 0 && share < 0.1);
  $("usage").title = [
    t("{n} tokens used ({input} input, {output} output) in {requests} requests since {since}",
      { n: fullNumber(u.used_tokens), input: fullNumber(u.input_tokens), output: fullNumber(u.output_tokens),
        requests: fullNumber(u.requests), since: u.since }),
    t("today {n} tokens in {requests} requests", { n: fullNumber(u.day_input_tokens + u.day_output_tokens),
                                                   requests: fullNumber(u.day_requests) }),
    rest != null ? t("{rest} of {credit} tokens left: an estimate of the program on the PC, the real balance is on " +
                     "platform.inceptionlabs.ai", { rest: fullNumber(rest), credit: fullNumber(credit) })
                 : t("credit not set in the program on the PC"),
    u.exhausted ? t("Inception answered 402: credit used up or billing not active") : "",
    u.last_error ? t("last error ({at}): {message}", { at: u.last_error.at, message: u.last_error.message }) : "",
  ].filter(Boolean).join("\n");
}
// after every evaluation: one refresh every 2 seconds at most, and always one after the last (end of a CSV)
function usageSoon() {
  if (!usageOn || usageTimer) return;
  usageTimer = setTimeout(() => { usageTimer = 0; refreshUsage(); }, Math.max(0, 2000 - (Date.now() - usageLast)));
}

function batchParallel(choice, modelId, planned) {
  // rows of the CSV run together: "auto" = for a flow the calculation of the PC (planned: parallel requests of the models
  // divided by the blocks that use them), for a module the parallel requests of its model, otherwise the fewest among the loaded
  if (choice !== "auto") return Math.max(1, Number(choice) || 1);
  if (planned) return Math.max(1, Math.min(64, planned));
  const own = models.find((m) => m.id === modelId && m.loaded && m.parallel);
  const slots = own ? [own.parallel] : models.filter((m) => m.loaded && m.parallel).map((m) => m.parallel);
  return Math.max(1, Math.min(64, slots.length ? Math.min(...slots) : 4));
}

function showView(view) {
  $("work").hidden = view !== "work";
  $("flows-view").hidden = view !== "flows";
  $("guide").hidden = view !== "guide";
  $("docs").hidden = view !== "docs";
  $("history").hidden = view !== "history";
  $("genera-view").hidden = view !== "genera";
  for (const b of $("views").querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.view === view));
  if (view === "docs" || view === "guide") renderDocs();
  if (view === "guide") renderGuide();
  else if (view === "flows") openFlows();
  else if (view === "history") openHistory();
  else if (view === "genera") openGenera();
  else if (view === "work") scheduleWires();
}

