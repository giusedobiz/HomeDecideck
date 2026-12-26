"""Speed of the modules: the questions of a module split into parallel calls, when it really pays.

A decision model answers all the questions of a module in one call. LM Studio however evaluates together, in the
parallel slots of the model, the requests that arrive together: in some cases 8 calls with one question finish
before one call with 8. Whether it pays is only told by a measurement, and the program decides on its own:

1. The first time a module with at least 2 questions runs on a decision model of the PC without a valid plan, the
   usual single call gives the answer and, in the same round, within a time budget (3 times the call, from 3
   to 20 s), a few splits are tried (misura.py, mode "rapida"). The module keeps the fastest one that gives the same
   answers (probability difference within 0.02 for every question), or "one call".
2. From then on, wherever the module runs (Evaluate and the page's CSV, /lmsnet/run, module blocks of the flows,
   bodies of Loop and Video) the questions start in parallel groups and the answers are put back together in the
   original order and in the same format (esecuzione.py). The shared context reduces the groups; the questions are split
   only with LM Studio idle: with other evaluations running (on any model: the GPU is one), for the rows of a CSV in
   parallel and for the blocks of a flow that start together, one call (the plan is measured with LM Studio idle; under
   load splitting reads the text again and fills the context, registro.py and servizio.py).
3. Optimize now (page and API) runs the complete test: the chain 8 -> 7 + 1 -> 6 + 1 + 1 -> ... -> 8 x 1 and the
   balanced splits, with time and accuracy of each one (misura.py, mode "completa").
4. The plan expires on its own (piano.py) if the questions, the model, the parallel requests, the context, the pieces or
   the number of images change, or if the text leaves its range (half to double the measured tokens).
Models in the cloud are never split (limits on requests per minute and costs per token).

Measured on this PC (RTX 5090, Oct 25, 2026): d1-3b and span-02 read the whole text again in every call and calls
made together do not shorten the reading, so with long texts the single call wins (e.g. run-tests.php on
span-02: 9 questions in one call 6.6 s, in 2 groups 13.7 s, 9 with one each 43 s). The automatic measurement finds it
out at the first step (2 groups) and saves "one call".

The program only uses `import ottimizza` and `ottimizza.X`. Modules:
    divisioni   candidates, costs, limits of slots and context, reduction of the groups
    confronto   accuracy of the answers
    esecuzione  requests in groups, answers put back together, salts for the cold tests
    misura      measurement algorithm (quick and complete) and decision
    piano       format, validity and cleaning of the plan saved in the module
    registro    state in memory: one measurement per model, pauses, suspensions, reserved slots
    servizio    the decision for every evaluation, the automatic measurement, Optimize now
    taratura    the cost profile of every decision model (Calibrate now, and on its own with LM Studio idle): with the
                profile a module for which splitting cannot pay is not measured, and the capacity of the context is
                known beforehand
    testo_prova the synthetic text and the questions of the calibration"""
from .divisioni import *  # noqa: F401,F403
from .confronto import *  # noqa: F401,F403
from .esecuzione import *  # noqa: F401,F403
from .misura import *  # noqa: F401,F403
from .piano import *  # noqa: F401,F403
from .registro import *  # noqa: F401,F403
from .servizio import *  # noqa: F401,F403
from .taratura import *  # noqa: F401,F403
