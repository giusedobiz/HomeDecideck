// ---------- the hint above the canvas (how to move around, how to pull a wire): closed once, it stays closed on this
// browser (localStorage: only a convenience, without storage it has to be closed every time)
try { if (localStorage.getItem("lmsnet_suggerimento_tela") === "chiuso") $("board-hint")?.remove(); } catch (e) { /* no storage */ }  // it: stored value
$("board-hint-x")?.addEventListener("click", () => {
  $("board-hint")?.remove();
  try { localStorage.setItem("lmsnet_suggerimento_tela", "chiuso"); } catch (e) { /* no storage: it closes only now */ }  // it: stored value
});
