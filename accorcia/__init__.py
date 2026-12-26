"""Shorter prompt: an LLM shortens the fixed text of the input, the instructions, the yes/no texts and the descriptions of
a module; the decision model of the module checks on the examples that the answers do not change; the report shows gains and
changes, to accept or not; the automatic mode applies the checked changes on its own (the original stays, to go back).

What is never touched: names, types, values of the choices, labels of the levels, {{variables}}, format, number and order
of questions, choices and levels. No text is emptied. The decision model does not see the names of the questions, so the
short instructions must stay clear on their own. Answers are compared, never a judgement of the LLM on the meaning:
tolerance = 0.02 + noise of the model (at most 0.05), and no answer on the other side of a threshold of the flows.

Measured on Oct 26 on 51 modules: the gain is worth it in large modules (a code check −258 tokens, −21%, two
modules with 8 yes/no questions −142); in small modules up to 60% of the call is a fixed cost (18 tokens per question,
~6 per choice) and the check does not pay off: the estimate of the potential says so before any call is spent.

The program only uses `import accorcia` and `accorcia.X`; no file imports LMStudioNet.pyw (calls to the decision
model and to the LLM, stores, limits and profile arrive as dependencies). Modules:
    elementi    the parts that can be shortened, the changes on a copy, the word by word differences, the warnings
    vincoli     the checks of the code on every proposal and on the whole module
    esempi      real examples (Evaluate, CSV of the page, csv/) and the LLM's, choice, duplicates, coverage, fragility
    soglie      the thresholds of the flows that use the module and the "change of side"
    prompt      the System flows accorcia_prompt and esempi_prova (source of the prompts), JSON of the answer
    llm         the choice of the default LLM
    proposte    batches for the LLM, proposals by level and unit, feedback
    verifica    noise, tolerance, comparison, parallel evaluator, race, block and final check
    deriva      the average shift on the examples: the harmful changes hidden by the noise
    guadagni    potential, real tokens, expected time, totals, break-even
    originale   structure of the module, prompt_originale record, return to the original, compact report
    automatico  when to shorten on its own and the background round
    servizio    Accorciatore: accorcia and applica with events, reports in memory"""
from .elementi import *  # noqa: F401,F403
from .vincoli import *  # noqa: F401,F403
from .esempi import *  # noqa: F401,F403
from .soglie import *  # noqa: F401,F403
from .prompt import *  # noqa: F401,F403
from .llm import *  # noqa: F401,F403
from .proposte import *  # noqa: F401,F403
from .deriva import *  # noqa: F401,F403
from .verifica import *  # noqa: F401,F403
from .guadagni import *  # noqa: F401,F403
from .originale import *  # noqa: F401,F403
from .automatico import *  # noqa: F401,F403
from .servizio import *  # noqa: F401,F403
from . import elementi, vincoli, esempi, soglie, prompt, llm, proposte, deriva, verifica, guadagni, originale, automatico, servizio  # noqa: E401,F401,E402
