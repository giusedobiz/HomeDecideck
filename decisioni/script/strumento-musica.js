// ---------- Music block (like strumenti/musica.py): a song from a style and a text with YuE2 on the PC (48 kHz, in
// risultati/musica). Empty text = instrumental. The output score goes to spartito of another Music block.
NODE_KIND.musica = t("Music");
const MUSICA_OUT = {
  audio: ["text", t("the file of the song in risultati/musica (.wav or .flac): it goes to the Speech block or to Brain " +
                    "activity")],
  secondi: ["number", t("how long the song lasts")],
  troncata: ["bool", t("yes if it stopped at the chosen maximum (fading out)")],
  strumentale: ["bool", t("yes if it has no voice (empty lyrics)")],
  seme: ["number", t("the seed used")],
  spartito: ["text", t("the ABC score the model wrote: on “music_score” of another Music block, the same melody")],
};
const MUSICA_AIUTO = [
  t("Style: genre, voice, instruments, language and tempo, in English or in Italian (“English pop, female vocal, " +
    "acoustic guitar, 100 BPM”). Lyrics: the sections in square brackets, [Verse] and [Chorus]; empty = instrumental."),
  t("It lasts as long as the score the model writes (~1 minute for a verse and a chorus of four lines); “at most” stops " +
    "it earlier, fading out. ~0.4 s of computing per second of song."),
  t("Text, style, seed and score can arrive from a wire: the text from an LLM, the seed from the round of a Loop, the " +
    "score from another Music block (the same melody in another style)."),
];
function musicaDefaults(node) {
  node.values ||= {};
  node.stile ??= t("English pop, female vocal, acoustic guitar, 100 BPM"); node.testo ??= "";
  node.max_secondi ??= 0; node.formato ||= "wav"; node.cot ||= "full"; node.seme ??= ""; node.low_vram ??= false; node.nome ??= "";
}
function musicaCampoTesto(node) {
  const f = toolField("textarea", { value: node.testo ?? "", rows: 5,
                                    placeholder: t("[Verse]\n…\n\n[Chorus]\n… (empty: instrumental)") },
                      "testo", t("Lyrics of the song"));  // it: stored names
  f.addEventListener("change", () => { node.testo = f.value.trim(); scheduleFlowCheck(); });
  return f;
}
TOOLS.musica = {
  label: t("Music (song)"),
  desc: t("a song from a style and a text, with YuE2 on the PC (empty text: instrumental)"),
  title: portName("musica"), prefix: "mu",
  hidden: () => !strumentiStato.musica?.consentito,
  gpu: true,
  create: () => ({ title: "", stile: t("English pop, female vocal, acoustic guitar, 100 BPM"), testo: "", max_secondi: 0, formato: "wav",
                   cot: "full", seme: "", low_vram: false, nome: "", values: {} }),
  render(node, box, body) {
    box.append(port(node.id, "in", GATE, "gate"));
    musicaDefaults(node);
    const cfg = el("div", "hcfg");
    const adv = el("details", "spiega");
    adv.append(el("summary", "", t("Advanced")),
               griglia(campo(t("Seed"), campoTesto(node, "seme", t("Seed (empty: random)"), t("random")), t("empty: random")),
                       campo(t("Format"), campoScelta(node, "formato", t("Format of the file"), [["wav", "wav"], ["flac", "flac"]]), ""),
                       campo(t("Score##music"), campoScelta(node, "cot", t("Score##music"),
                                                            [["full", t("melody, chords")], ["melody", t("melody only")],
                                                             ["off", t("none (faster)")]]), ""),
                       campo(t("Name of the file"), campoTesto(node, "nome", t("Start of the name of the file"),
                                                               t("e.g. jingle")), t("in risultati/musica"))),
               toolCheckbox(node, "low_vram", "low_vram", t("little memory (~6 GB of GPU instead of ~12)")));
    cfg.append(toolTitle(node, t("name of the block, e.g. jingle")),
               el("p", "lead", t("A song from a style and a text.")),
               campo(t("Style"), campoTesto(node, "stile", t("Style: genre, voice, instruments, language, tempo"),
                                            t("English pop, female vocal, 100 BPM")), ""),
               campo(t("Lyrics"), musicaCampoTesto(node), t("[Verse] and [Chorus]; empty: instrumental")),
               campo(t("At most"), campoNumero(node, "max_secondi", t("Seconds at most (0: as long as the score lasts)"), 0, 360, 0),  // it: stored names
                     t("seconds (0: all of it)")),
               spiega(t("How it works"), ...MUSICA_AIUTO), adv);
    if (!strumentiStato.musica?.consentito) cfg.append(el("p", "fine bad", strumentiStato.musica?.motivo || t("Music is not allowed on the PC.")));
    body.append(cfg, gateInfo(node));
    for (const ingresso of ["testo", "stile", "seme", "spartito"]) renderTextInput(node, body, ingresso);  // it: stored names
    body.append(el("p", "fnode-section", t("outputs")));
    for (const [name, kind] of this.outputs(node)) body.append(outRow(node.id, name, kind));
  },
  outputs: () => Object.entries(MUSICA_OUT).map(([name, [kind]]) => [name, outWord(kind)]),
  kind: (node, output) => ({ number: "number", bool: "bool" })[MUSICA_OUT[output]?.[0]] || "text",
  values: () => null,
  shape: (node) => JSON.stringify([node.title, node.formato]),
  cell(output, value) { return output === "audio" ? short(String(value).split(/[\\/]/).pop(), 24) : short(cellValue(this, output, value), 18); },
  longOutputs: ["audio", "spartito"],
  tipOutput(node, output, card) {
    card.sub = t("output of {block}, {kind}", { block: nodeLabel(node), kind: KIND_TEXT[this.kind(node, output)] || t("text") });
    card.lines.push(MUSICA_OUT[output]?.[1] || t("output that is no longer in the block"));
    card.after.push(TRAVEL[this.kind(node, output)] || TRAVEL.text);
    const last = toolLast(node, output);
    if (last != null && output !== "spartito") card.now = t("Last run: {value}", { value: last });
  },
  tipInput(node, input, card) {
    const src = sourceOf(node.id, input);
    card.title = t("{input} (optional)", { input: inputName(node, input) });
    card.sub = t("of {block}", { block: nodeLabel(node) });
    if (src) card.lines.push(t("Receives {source}: it wins over the field of the block.", { source: sourceName(src) }));
    else if (String(node.values?.[input] ?? "").trim()) card.lines.push(t("No wire: “{value}”.", { value: short(node.values[input], 80) }));
    else card.lines.push(input === "spartito" ? t("No wire: the model writes a new score.") : t("No wire: the field {input} of the block is used.", { input: inputName(node, input) }));
  },
  branches: false,
};
