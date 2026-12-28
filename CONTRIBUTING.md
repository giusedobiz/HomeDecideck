# Contributing

Thank you for having a look. Questions go to [Discussions](https://github.com/giusedobiz/HomeDecideck/discussions); how we treat each other is in [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). The most useful things, in order:

1. **Tell us how it runs on your graphics card.** Everything was tried on one RTX 5090. A line with your card, the blocks you used and the times is already a great help: use the "Tried on another card" form.
2. **Report what does not work**, with the bug form. Never paste your password, your keys or `config.json`.
3. **Propose a change.** For anything bigger than a small fix, open an issue first, so nobody works for nothing.

If you send code:

- One feature, one small module, attached with one line: blocks live in `strumenti/` and `decisioni/script/`.
- Texts for people are written in English inside `t("...")`; the Italian goes in `lingue/it/`. If you do not speak Italian, leave it out and say so.
- The page is built from `decisioni/` with `py build_page.py`. Do not commit `decisioni.html`.
- No new service is contacted without the user asking for it.

By sending a change you agree that it is released under the MIT licence of the project.
