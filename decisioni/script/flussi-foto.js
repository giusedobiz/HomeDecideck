// ---------- photo for the run of a flow (Run section): an uploaded photo is only for the runs of now (it travels with the
// request, it stays nowhere); with “save it on the PC” it stays in assets/foto to be used again, chosen from the list or
// read by name by a block (foto/name.jpg). The section is there only if the flow has a block that accepts images
// (imageInputs in its TOOLS: Depth, Brain activity...); the photo also goes to the modules of the flow, which look at it
// together with the text.
let flowFoto = null;  // {data, nome, salvata}: the photo of the next runs

// the photo goes with the run only if the open flow uses it (a block with imageInputs): never in secret to the modules
const flowFotoImmagini = () => (flowFoto && flowUsaFoto() ? [flowFoto.data] : []);
// usaFotoEsecuzione is a yes/no or a function of the node (Python: only if the function has an image parameter)
const flowUsaFoto = () => Boolean(flowDraft?.nodes.some((n) => {
  const u = TOOLS[n.type]?.usaFotoEsecuzione;
  return typeof u === "function" ? u(n) : u;
}));

function renderFlowFoto() {
  const box = $("run-foto");
  if (!box) return;
  box.hidden = !flowUsaFoto();
  const img = $("f-foto-anteprima");
  img.hidden = !flowFoto;
  if (flowFoto) { img.src = flowFoto.data; img.alt = t("photo {name}", { name: flowFoto.nome }); }
  $("f-foto-nome").textContent = !flowFoto ? t("no photo: the blocks that read a photo (Depth, Brain activity) without a wire will give an error")
    : `${flowFoto.nome}${flowFoto.salvata ? t(" (saved on the PC)") : t(" (only for now)")}`;
  $("f-foto-togli").hidden = !flowFoto;
  $("f-foto-elimina").hidden = !flowFoto?.salvata;
}

async function refreshFlowFotoSalvate(scelta) {
  const sel = $("f-foto-salvate");
  try {
    const { foto } = await e2eJson("GET", "/lmsnet/foto");
    sel.textContent = "";
    sel.add(new Option(foto.length ? t("saved photos ({n})…", { n: foto.length }) : t("no saved photo"), ""));
    for (const f of foto) sel.add(new Option(`${f.nome} · ${decimal(f.byte / 1024, 0)} KB`, f.nome));
    sel.value = scelta && foto.some((f) => f.nome === scelta) ? scelta : "";
  } catch {
    sel.textContent = "";
    sel.add(new Option(t("saved photos not available"), ""));
  }
}

const leggiFile = (file) => new Promise((ok, ko) => {
  const r = new FileReader();
  r.onload = () => ok(r.result);
  r.onerror = () => ko(new Error(t("the photo could not be read")));
  r.readAsDataURL(file);
});

async function caricaFlowFoto(file) {
  if (!file) return;
  if (!file.type.startsWith("image/")) return setStatus(t("An image is needed (JPEG, PNG, WebP...)."), true);
  try {
    flowFoto = { data: await leggiFile(file), nome: file.name, salvata: false };
    if ($("f-foto-salva").checked) await salvaFlowFoto();
    renderFlowFoto();
    setStatus(flowFoto.salvata ? t("Photo {name} ready for the run and saved on the PC.", { name: file.name }) : t("Photo {name} ready for the run.", { name: file.name }));
  } catch (e) {
    setStatus(e.message, true);
  }
}

async function salvaFlowFoto() {
  if (!flowFoto || flowFoto.salvata) return;
  const { foto } = await e2eJson("POST", "/lmsnet/foto", { nome: flowFoto.nome, data: flowFoto.data });
  flowFoto = { ...flowFoto, nome: foto.nome, salvata: true };
  await refreshFlowFotoSalvate(foto.nome);
}

async function scegliFlowFoto(nome) {
  if (!nome) return;
  try {
    const { data } = await e2eJson("POST", "/lmsnet/foto/leggi", { nome });
    flowFoto = { data, nome, salvata: true };
    renderFlowFoto();
  } catch (e) {
    setStatus(e.message, true);
  }
}

async function eliminaFlowFoto() {
  if (!flowFoto?.salvata || !confirm(t("Delete the photo {name} from the PC?", { name: flowFoto.nome }))) return;
  try {
    await e2eJson("POST", "/lmsnet/foto/elimina", { nome: flowFoto.nome });
    setStatus(t("Photo {name} deleted from the PC.", { name: flowFoto.nome }));
    flowFoto = null;
    await refreshFlowFotoSalvate();
    renderFlowFoto();
  } catch (e) {
    setStatus(e.message, true);
  }
}

$("f-foto-file").addEventListener("change", () => {
  const file = $("f-foto-file").files[0];
  $("f-foto-file").value = "";
  caricaFlowFoto(file);
});
$("f-foto-salvate").addEventListener("change", () => scegliFlowFoto($("f-foto-salvate").value));
$("f-foto-salva").addEventListener("change", async () => {
  if (!$("f-foto-salva").checked || !flowFoto || flowFoto.salvata) return;
  try { await salvaFlowFoto(); renderFlowFoto(); setStatus(t("Photo {name} saved on the PC.", { name: flowFoto.nome })); } catch (e) { setStatus(e.message, true); }
});
$("f-foto-togli").addEventListener("click", () => { flowFoto = null; $("f-foto-salvate").value = ""; renderFlowFoto(); });
$("f-foto-elimina").addEventListener("click", eliminaFlowFoto);
