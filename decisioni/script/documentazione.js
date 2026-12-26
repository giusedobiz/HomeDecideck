// ---------- documentation: examples filled in with the current address, model and variables
// Every example is one text: the Italian version, with Italian names, is in the catalogue. The names of the program's own
// inputs, outputs and keys (risposta, modifiche...) are the stored ones, in every language.
const DOCS = {
  install: N_(`pip install cryptography
# download decision_client.py (link above) into the folder of your project`),
  basic: N_(`import os
from decision_client import DecisionClient, predicate, choice, score

dc = DecisionClient("{SERVER}", os.environ["LMSNET_PASSWORD"])
print(dc.models())

text = "You charged me twice, it is the third time it happens!"

print(dc.is_true(text, "Is the customer angry?"))                    # e.g. 0.86
print(dc.choose(text, "Department?", ["billing", "technical", "sales"]))
print(dc.rate(text, "How urgent is it?", ["low", "medium", "high"]))

# several questions on the same input, in one request
answers = dc.ask(text, [
    predicate("angry", "Is the customer angry?"),
    choice("department", "Which department should it go to?", ["billing", "technical", "sales"]),
    score("urgency", "How urgent is it?", ["low", "medium", "high"]),
], model="{MODEL}")
print(answers["department"]["choice"], answers["urgency"]["score"])

# Inception in the cloud (it needs the key in the program on the PC): same code, another model
print(dc.is_true(text, "Is the customer angry?", model="inception/mercury-decide"))
usage = dc.usage()
print(usage["used_tokens"], "tokens used,", usage["remaining_tokens"], "left")

# parallel requests and context of a model: the PC loads it again if it is in memory
dc.set_model_settings("{MODEL}", parallel=8, context=8192)`),
  inputs: N_(`# JSON: object or list, read as data
dc.ask({"order": 98213, "payments": [129.90, 129.90], "note": "double charge"},
       [predicate("double", "Did the customer pay twice?")])

# conversation: the model evaluates it as a whole
dc.ask([{"role": "system", "content": "Support chat of an online shop."},
        {"role": "user", "content": "Where is my order?"},
        {"role": "assistant", "content": "It is out for delivery, it arrives tomorrow."},
        {"role": "user", "content": "Tomorrow? You said yesterday!"}],
       [predicate("angry", "Is the last message of the customer angry?")])

# images, more than one too and also without text
dc.ask(None, [predicate("damaged", "Is the parcel damaged?")], images=["parcel1.jpg", "parcel2.jpg"])`),
  questions: N_(`# yes/no with the meaning of true and false (useful when the question is nuanced)
predicate("damage", "Is the product damaged?",
          if_true="the product does not work or is broken",
          if_false="only the packaging is ruined, the product is intact")

# choice: from 2 to 255 options, optional description
choice("department", "Who takes care of it?", ["shipping", "support", "billing"])
choice("department", "Who takes care of it?", {"shipping": "lost or late parcels", "support": None})

# score: from 2 to 10 levels, starting from the lowest
score("severity", "How serious is it from 1 to 10?", [str(i) for i in range(1, 11)])
score("urgency", "How urgent is it?", {"low": "can wait", "high": "right away"})`),
  templates: N_(`# runs the saved module "{TEMPLATE}" setting its variables
answers = dc.run("{TEMPLATE}"{VARS_PY})
for name, answer in answers.items():
    print(name, answer)

# dynamic options: changes the choices of a question only for this call
answers = dc.run("{TEMPLATE}"{VARS_PY},
                 options={"department": ["billing", "shipping", "technical"]})

# speed: tries the splits of the questions into parallel calls with this input and saves the fastest one
done = dc.optimize_template("{TEMPLATE}"{VARS_PY},
                            on_event=lambda ev: print(ev["event"], ev.get("id", ""), ev.get("ms", "")))
print(done["piano"]["esito"], done["piano"].get("gruppi"), done["piano"]["motivo"])
dc.set_optimization("{TEMPLATE}", auto=False)  # this module is no longer measured by itself
dc.set_optimization("{TEMPLATE}", clear=True)  # removes the plans: a single call (or it is measured again)

# shorter prompt: an LLM shortens texts, instructions and descriptions, the decision model checks the answers
report = dc.shorten_template("{TEMPLATE}"{VARS_PY},
                             on_event=lambda ev: print(ev["event"], ev.get("esito", "")))
for m in report["modifiche"]:
    print(m["id"], m["esito"], m["token_tolti"], [(p["prima"], p["dopo"]) for p in m["parti"]])
print(report["totali"]["token_prima"], "->", report["totali"]["token_dopo"], "tokens per call")
dc.apply_shortening("{TEMPLATE}", report=report["id"])               # all the checked changes
dc.apply_shortening("{TEMPLATE}", ["p7", "p9"], report=report["id"])  # only some: the PC does the check again
dc.apply_shortening("{TEMPLATE}", original=True)                     # back to the original text
dc.apply_shortening("{TEMPLATE}", auto=True)                         # shortens by itself when the module changes

# generates with the LLM of the PC (flint by default) in the area of the client: DecisionClient(..., area="customers")
draft = dc.create_template_with_llm("I read emails: refund yes or no, department and urgency", save=True)
print(draft["modulo"]["name"], draft["esempio"])
new = dc.create_flow_with_llm("Sort the emails and write a reply to those who ask for a refund", save=True)
print(new["flusso"]["name"], new["moduli"], new["errori"])  # moduli: the ones that were missing, already saved

# creates or updates a module from the code: text, JSON or conversation input
dc.save_template(
    "orders",
    {"customer": "{{customer}}", "order": "{{order}}", "message": "{{message}}"},
    [predicate("urgent", "Must it be handled today for {{customer}}?"),
     choice("department", "Department?", ["shipping", "billing"])],
    description="Sorts the orders",
)
print([t["name"] for t in dc.templates()])
print(dc.run("orders", customer="Anna", order="77", message="lost parcel")["department"]["choice"])`),
  guideApi: N_(`import os
from decision_client import DecisionClient

dc = DecisionClient("{SERVER}", os.environ["LMSNET_PASSWORD"])

# one case: the fields of the Input are passed by name
result = dc.run_flow("example_routing", customer="John Smith", plan="Premium",
                     message="You charged me twice, I want my money back.")
print(result["row"]["customer_support.department"], result["row"]["condizione"])  # condizione: the condition block

# many cases from a CSV (one column per field): it writes example_risultati.csv
dc.run_flow_csv("example_routing", "example.csv")

# from the terminal
#   python decision_client.py --server {SERVER} --flow example_routing --csv example.csv`),
  flows: N_(`# runs a saved flow: the input fields are passed by name
result = dc.run_flow("routing", customer="John", message="You charged me twice!")
print(result["row"])          # one column for every module and condition

# every step while it happens
dc.run_flow("routing", {"customer": "Anna", "message": "The parcel has not arrived"},
            on_event=lambda e: print(e["id"], e["status"]) if e["event"] == "node" else None)

# checks the mismatches between outputs and inputs without running
for flow in dc.flows():
    for error in flow["check"]["errors"]:
        print(flow["name"], error["message"])

# a whole CSV: one row = one run, 8 rows together (parallel slots of the model)
dc.run_flow_csv("routing", "customers.csv", workers=8)     # it writes customers_risultati.csv

# independent blocks of the same flow run together (default 4, 1 = one at a time)
dc.run_flow("routing", customer="Anna", message="...", parallel=8)

# the names of the blocks' own inputs and outputs (risposta, testo, valore, @attiva...) are Italian in every language

# HTTP request block: the request starts from the PC, with the {{variables}} filled in
from decision_client import http_node
ticket = http_node("h1", "https://api.example.com/ticket/{{customer|url}}", "POST",
                   headers={"Authorization": "Bearer {{key}}", "X-Note": "{{message|base64}}"},
                   body={"department": "{{department}}", "text": "{{message}}"},   # JSON: automatic escape
                   extract={"number": "ticket.id"})     # outputs: status, ok, risposta, number
# encodings: {{name|url}} {{name|hex}} {{name|base64}} {{name|json}} {{name|raw}}
# without an encoding: percent-encoding in the address, urlencode in parameters and forms, escape in JSON

# Save results block: every run that reaches it adds a row to risultati/<file>.csv on the PC
from decision_client import output_node
save = output_node("o1", ["department", "urgency"], file="routing")   # columns = inputs to connect
print(dc.outputs())                                        # saved files: name, rows, size
rows = dc.read_output("routing.csv", rows=True)            # content, also as a list of rows

# Read the response block: reads JSON (or key=value) from any output and gives the chosen fields as outputs
from decision_client import parse_node
read = parse_node("p1", {"number": "ticket.id", "queue": "ticket.queue"})   # outputs: number, queue, number_esiste,
                                                                           # queue_esiste, valido, formato
# wire: {"from": "h1", "output": "risposta", "to": "p1", "input": "testo"}

# LLM block: writes a text with a language model (outputs: testo, token)
from decision_client import llm_node
write = llm_node("g1", "Reply to the customer {{customer}} (department {{department}}): {{message}}",
                 model="qwen3-1.7b", system="You are the support of an online shop.", max_tokens=200)

# tools without models: Transform text, Calculate, Switch, Merge
from decision_client import transform_node, calc_node, switch_node, merge_node
order = transform_node("t1", "extract", pattern=r"[A-Z]-\\d{4}")              # outputs: testo, trovato (sì/no)
priority = calc_node("k1", "urgency * 2 + refund", ["urgency", "refund"])    # output: risultato
sort = switch_node("s1")               # branches from the options of what arrives on "valore", plus "altro"
# branch: {"from": "s1", "output": "billing", "to": "m2", "input": "@attiva"}
outcome = merge_node("u1", ["method", "text"], values={"text": "to be decided"})   # first available: valore, da
body = merge_node("u2", ["customer", "department"], mode="json")   # output json: HTTP body writing only "{{json}}"
# Browser block: the page opens in Chrome on the PC (minimized, temporary profile, without your session)
from decision_client import browser_node
page = browser_node("b1", "https://www.example.com/search?q={{product}}", wait="selector", wait_selector=".result",
                    extract={"price": ".result .price", "link": ("a.result", "href")}, screenshot="viewport")
# outputs: status, ok, titolo, url, testo, price, link, screenshot
# the screenshot goes to a module: {"from": "b1", "output": "screenshot", "to": "m1", "input": "@immagini"}
# GPU memory and rows to run together for a saved flow
plan = dc.plan("routing")
print(plan["fits"], plan["max_rows"], plan["notes"])`),
  cli: N_(`set LMSNET_PASSWORD=your-password            (Windows; on Linux and macOS: export LMSNET_PASSWORD=...)
python decision_client.py --server {SERVER} --flows
python decision_client.py --server {SERVER} --flow routing --var customer="John" --var message="..."
python decision_client.py --server {SERVER} --flow routing --csv customers.csv --workers 8
python decision_client.py --server {SERVER} --templates
python decision_client.py --server {SERVER} --run {TEMPLATE}{VARS_CLI}
python decision_client.py --server {SERVER} --optimize {TEMPLATE}{VARS_CLI}
python decision_client.py --server {SERVER} --optimize-auto {TEMPLATE}=no
python decision_client.py --server {SERVER} --shorten {TEMPLATE}{VARS_CLI}
python decision_client.py --server {SERVER} --shorten-apply {TEMPLATE}=r-3f9a1c2b:all
python decision_client.py --server {SERVER} --shorten-original {TEMPLATE}
python decision_client.py --server {SERVER} --list
python decision_client.py --server {SERVER} --input "You charged me twice!" --predicate "Is the customer angry?"
python decision_client.py --server {SERVER} --input "..." --choice "Department?" --options billing,technical,sales
python decision_client.py --server {SERVER} --input "..." --score "Urgency?" --levels low,medium,high --json
python decision_client.py --server {SERVER} --input "{\\"order\\": 12}" --json-input --predicate "Is there an order number?"
python decision_client.py --server {SERVER} --image photo1.jpg --image photo2.jpg --predicate "Is there a person?"`),
  response: N_(`{
  "angry":      {"type": "predicate", "name": "angry", "probability": 0.86},
  "department": {"type": "choice", "name": "department", "choice": "billing", "confidence": 0.96,
                 "probabilities": [{"value": "billing", "probability": 0.98},
                                   {"value": "technical", "probability": 0.01}, ...]},
  "urgency":    {"type": "score", "name": "urgency", "score": 1.56, "confidence": 0.34,
                 "probabilities": [{"value": 0, "label": "low", "probability": 0.12}, ...]}
}`),
};

function renderDocs() {
  // the address is the one the page was opened from (tunnel) or the one written in the login (saved file)
  const origin = location.protocol.startsWith("http") ? location.origin : "";
  const srv = (server || $("server").value.trim() || origin || t("https://your-public-address")).replace(/\/+$/, "");
  const model = $("model").value || t("DECISION-MODEL-NAME");
  const template = $("tpl-name").value.trim() || t("customer_support");
  const names = variableNames(editorTexts());
  const values = currentValues();
  const sample = (name) => JSON.stringify((values[name] || t("value##sample")).replace(/\s+/g, " ").slice(0, 40));
  const varsPy = names.map((n) => `, ${n}=${sample(n)}`).join("");
  const varsCli = names.map((n) => ` --var ${n}=${sample(n)}`).join("");
  for (const pre of document.querySelectorAll("pre[data-tpl]")) {
    pre.textContent = t(DOCS[pre.dataset.tpl]).replaceAll("{SERVER}", srv).replaceAll("{MODEL}", model)
      .replaceAll("{TEMPLATE}", template).replaceAll("{VARS_PY}", varsPy).replaceAll("{VARS_CLI}", varsCli);
  }
  $("client-link").href = /^https?:\/\//.test(srv) ? `${srv}/decision_client.py` : "decision_client.py";
  $("guide-link").href = /^https?:\/\//.test(srv) ? `${srv}/llms-guide.md?lang=${language}` : "llms-guide.md";
}

for (const codeBox of document.querySelectorAll(".code")) {
  const button = el("button", "", t("Copy"));
  button.type = "button";
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(codeBox.querySelector("pre").textContent);
      button.textContent = t("Copied");
    } catch {
      button.textContent = t("Select and copy");
    }
    setTimeout(() => { button.textContent = t("Copy"); }, 1500);
  });
  codeBox.append(button);
}

