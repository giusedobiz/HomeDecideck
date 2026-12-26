"""Create module with the LLM: in the Modules tab of every area (not in System), under "New", you describe in words what the
module must do and a LOCAL LLM (in LM Studio; you can choose it, default flint: recursivesi/flint, config crea_modulo_llm)
designs it: name, description, text of the input with the {{variables}}, yes/no, choice or level questions with their
options, and an example of values. The draft goes to the editor, it is NOT saved on its own: you look at it, try it with
Evaluate and save it with "Save template".

The program only uses `import crea_modulo` and `crea_modulo.X`. Modules:
    prompt    the System flow "crea_modulo" (source of the prompt, it can be seen and copied, not edited)
    bozza     the answer of the LLM -> a valid module: names in snake_case and unique, types, options, levels, variables,
              example (pure functions)
    modifica  the answer of the LLM on a module that already exists: only what the LLM rewrote changes (pure functions)
    servizio  Creatore: events start, carico, scrittura, correzione, done (modulo, esempio, note) | error"""
from .prompt import *  # noqa: F401,F403
from .bozza import *  # noqa: F401,F403
from .modifica import *  # noqa: F401,F403
from .servizio import *  # noqa: F401,F403
from . import prompt, bozza, modifica, servizio  # noqa: E401,F401,E402
