"""Create flow with the LLM: in the Flows tab of every area (not in System), under "New", you describe in words what the
flow must do and a LOCAL LLM (the same as Create module: you can choose it, default flint, config crea_modulo_llm) designs
it with a list of actions written in the prompt: it creates the missing modules (with Create module), then it writes blocks
and wires; the program checks it like the page and sends it back the errors until it is right. The flow goes on the canvas,
it is NOT saved on its own (the new modules it uses are: without them the check and Run would not work).

The program only uses `import crea_flusso` and `crea_flusso.X`. Modules:
    catalogo  the blocks explained to the LLM (type, fields, inputs, outputs, example) and the rules of the wires
    contesto  the modules and the flows of the area in a few lines
    prompt    the System flow "crea_flusso" (source of the prompt, it can be seen and copied, not edited)
    bozza     the answer of the LLM -> a flow of the program: names, types, wires, positions, example (pure functions)
    servizio  Progettista: events start, carico, passo, moduli, modulo, correzione, done | error"""
from .catalogo import *  # noqa: F401,F403
from .contesto import *  # noqa: F401,F403
from .prompt import *  # noqa: F401,F403
from .bozza import *  # noqa: F401,F403
from .servizio import *  # noqa: F401,F403
from . import catalogo, contesto, prompt, bozza, servizio  # noqa: E401,F401,E402
