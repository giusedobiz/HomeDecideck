// ---------- more ready examples (second series, added: 2), written in English like the ones of guida.js: code from a URL,
// emails with an LLM, contracts, sales leads, feedback, messages in other languages. The Examples area gets them even if it
// had already been prepared (aree.js).
// @words page_examples
const exampleData = (data) => deep(data, WORDS_page_examples[language] || {});
GUIDE_EXAMPLES.push(...exampleData([{
  added: 2,
  title: "Check a code file from a URL",
  what: "An HTTP request downloads a code file (here from php-src on GitHub); if the download succeeds the module reads " +
        "all of it, even if it is longer than the context of the model: the program splits it into pieces and evaluates " +
        "them in parallel. Calculate gives a score from 0 to 10 and, from 5 up, Save results writes it in a file on the " +
        "PC.",
  rule: "Condition on ok of the request; Calculate: the highest risk × 6 + level × 2, saved if ≥ 5",
  templates: [
    { name: "code_audit", description: "Looks for the dangerous points in a code file", state_format: "text",
      input: "File {{url}}:\n{{code}}",
      questions: [q.yes("runs_commands", "Does the code run system commands or other programs?",
                        "it uses exec, system, shell_exec, passthru, proc_open, popen or similar", "it runs no commands or programs"),
                  q.yes("unfiltered_input", "Does it use user data (GET, POST, cookies, arguments) without checking it?"),
                  q.yes("sql_query", "Does it build SQL queries by joining pieces of text instead of using parameters?"),
                  q.yes("writes_files", "Does it write, move or delete files on the disk?"),
                  q.rate("risk", "How risky is it on a public server?", { limited: "internal tool, no data from outside",
                                                                          moderate: "a few points to check",
                                                                          severe: "an attacker could exploit it" })] },
  ],
  flow: { name: "example_code_audit", description: "Downloads a code file, evaluates it in pieces and notes the risky ones",
          inputs: ["url"],
          nodes: [{ id: "start", type: "start", x: 40, y: 70 },
                  { id: "h1", type: "http", title: "download", method: "GET", url: "{{url}}", params: [], headers: [], body_type: "json",
                    body: "", form: [], extract: [], values: {}, timeout: 30, x: 340, y: 70 },
                  { id: "c1", type: "condition", op: "eq", value: "sì", x: 680, y: 70 },
                  { id: "m1", type: "module", template: "code_audit", x: 980, y: 70 },
                  { id: "k1", type: "calc", title: "total_score", formula: "arrotonda(max(runs_commands, sql_query, " +
                                                                           "unfiltered_input) * 6 + risk * 2, 1)",
                    inputs: ["runs_commands", "sql_query", "unfiltered_input", "risk"], values: {}, x: 1320, y: 70 },
                  { id: "c2", type: "condition", op: "gte", value: 5, x: 1320, y: 360 },
                  { id: "o1", type: "output", file: "", format: "csv", values: {}, x: 1660, y: 300,
                    columns: ["url", "risk", "total_score", "runs_commands", "sql_query", "unfiltered_input"] }],
          links: [lk("start", "url", "h1", "url"), lk("h1", "ok", "c1", "valore"), lk("c1", "vero", "m1", GATE),  // it: stored names
                  lk("h1", "risposta", "m1", "code"), lk("start", "url", "m1", "url"),  // it: stored names
                  lk("m1", "runs_commands", "k1", "runs_commands"), lk("m1", "sql_query", "k1", "sql_query"),
                  lk("m1", "unfiltered_input", "k1", "unfiltered_input"), lk("m1", "risk", "k1", "risk"),
                  lk("k1", "risultato", "c2", "valore"), lk("c2", "vero", "o1", GATE), lk("start", "url", "o1", "url"),  // it: stored names
                  lk("m1", "risk", "o1", "risk"), lk("k1", "risultato", "o1", "total_score"),
                  lk("m1", "runs_commands", "o1", "runs_commands"), lk("m1", "sql_query", "o1", "sql_query"),
                  lk("m1", "unfiltered_input", "o1", "unfiltered_input")] },
  sample: { url: "https://raw.githubusercontent.com/php/php-src/refs/heads/master/run-tests.php" },
  csv: [["url"],
        ["https://raw.githubusercontent.com/php/php-src/refs/heads/master/run-tests.php"],
        ["https://raw.githubusercontent.com/php/php-src/refs/heads/master/build/gen_stub.php"],
        ["https://raw.githubusercontent.com/php/php-src/refs/heads/master/Zend/zend_vm_gen.php"]],
}, {
  added: 2,
  title: "Reply to emails with an LLM",
  what: "The module tells whether the email asks for a reply, what it is about, how urgent it is and which tone to use; " +
        "if a reply is needed, an LLM block writes the draft in that tone. Merge composes the ready email (empty too, " +
        "when no reply is needed) and Save results puts everything in a file.",
  rule: "Condition on a yes/no: needs_reply ≥ 0.5, then the LLM receives the request type and the tone decided by the module",
  templates: [
    { name: "incoming_email", description: "Reads an email that arrived at customer service", state_format: "text",
      input: "Email from {{sender}}, subject “{{subject}}”:\n{{email}}",
      questions: [q.yes("needs_reply", "Is a written reply needed?",
                        "it asks a question or asks for something", "it is a notice, a newsletter or a thank-you"),
                  q.pick("request_type", "What is it about?", { order: "status or change of an order",
                                                                invoice: "payments and invoices",
                                                                information: "questions about products and services",
                                                                complaint: "a problem or a complaint" }),
                  q.rate("urgency", "How urgent is it?", { low: "within the week", medium: "by tomorrow", high: "today" }),
                  q.pick("tone", "Which tone should the reply have?", { friendly: "calm or satisfied customer",
                                                                        formal: "official request or from a company",
                                                                        reassuring: "worried or angry customer" })] },
  ],
  flow: { name: "example_email_llm", description: "Evaluates the emails and has an LLM write the draft reply",
          inputs: ["sender", "subject", "email"],
          nodes: [{ id: "start", type: "start", x: 40, y: 200 }, { id: "m1", type: "module", template: "incoming_email", x: 340, y: 70 },
                  { id: "c1", type: "condition", op: "gte", value: 0.5, x: 680, y: 70 },
                  { id: "g1", type: "llm", title: "draft", model: "", max_tokens: 400, temperature: 0.4, reasoning: false, values: {},
                    system: "You are the customer assistant of an online shop. Reply in English, briefly and to the " +
                            "point, without making up data that is not in the email.",
                    prompt: "Write the reply to the email from {{sender}} (subject: {{subject}}). Request type: " +
                            "{{request_type}}. Tone: {{tone}}.\n\nEmail received:\n{{email}}", x: 980, y: 70 },
                  { id: "u1", type: "merge", title: "ready_email", mode: "text", inputs: [], values: {},
                    template: "To: {{sender}}\nSubject: Re: {{subject}}\nUrgency: {{urgency}}\n\n{{reply}}", x: 1320, y: 200 },
                  { id: "o1", type: "output", file: "", format: "csv",
                    columns: ["sender", "request_type", "urgency", "draft"], values: {}, x: 1660, y: 200 }],
          links: [lk("start", "sender", "m1", "sender"), lk("start", "subject", "m1", "subject"),
                  lk("start", "email", "m1", "email"), lk("m1", "needs_reply", "c1", "valore"),  // it: stored names
                  lk("c1", "vero", "g1", GATE), lk("start", "sender", "g1", "sender"),
                  lk("start", "subject", "g1", "subject"), lk("m1", "request_type", "g1", "request_type"),
                  lk("m1", "tone", "g1", "tone"), lk("start", "email", "g1", "email"),
                  lk("start", "sender", "u1", "sender"), lk("start", "subject", "u1", "subject"),
                  lk("m1", "urgency", "u1", "urgency"), lk("g1", "testo", "u1", "reply"),  // it: stored names
                  lk("start", "sender", "o1", "sender"), lk("m1", "request_type", "o1", "request_type"),
                  lk("m1", "urgency", "o1", "urgency"), lk("u1", "testo", "o1", "draft")] },  // it: stored names
  sample: { sender: "Claire Foster", subject: "Order 4471 still not moving",
            email: "Good morning, I ordered the shoes ten days ago (order 4471) and the tracking has not moved for a " +
                   "week. I need them by Saturday, can you tell me something?" },
  csv: [["sender", "subject", "email"],
        ["Claire Foster", "Order 4471 still not moving", "I ordered ten days ago (order 4471) and the tracking has not " +
                                                         "moved for a week. I need them by Saturday."],
        ["Purchasing office, Delta Ltd", "Request for an electronic invoice", "Please send the invoice of order 4390 to our " +
                                                                              "recipient code M5UXCR1."],
        ["Supplier newsletter", "What's new in October", "Discover the new arrivals of the autumn season!"],
        ["Mark Gale", "Awful experience", "The product arrived broken and nobody answers the phone. I am very angry."]],
}, {
  added: 2,
  title: "Find the risky clauses in a contract",
  what: "Transform text cleans the spaces of the pasted contract; the module looks for automatic renewal, penalties, " +
        "exclusivity and liability without a cap; Calculate adds up the probabilities. If the alerts are at least 1.5 an " +
        "LLM lists the clauses to renegotiate, quoting the text. Merge keeps the note empty for the harmless contracts, " +
        "so Save results records them all.",
  rule: "Calculate: sum of the four yes/no answers; condition alerts ≥ 1.5 before the LLM",
  templates: [
    { name: "contract_clauses", description: "Looks for the unbalanced clauses of a contract", state_format: "text",
      input: "Contract with {{counterparty}}:\n{{contract}}",
      questions: [q.yes("automatic_renewal", "Does the contract renew by itself if it is not cancelled in time?"),
                  q.yes("penalties", "Are there penalties or costs if we withdraw or are late?"),
                  q.yes("exclusivity", "Is there an exclusivity obligation or a ban on working with others?"),
                  q.yes("unlimited_liability", "Is our liability for damages without a maximum cap?"),
                  q.rate("risk", "Overall, how unbalanced is it against us?", { balanced: "it can be signed",
                                                                                caution: "a few clauses to negotiate",
                                                                                unbalanced: "not to be signed as it is" })] },
  ],
  flow: { name: "example_contracts", description: "Looks for the risky clauses and has an LLM list what to renegotiate",
          inputs: ["counterparty", "contract"],
          nodes: [{ id: "start", type: "start", x: 40, y: 200 },
                  { id: "t1", type: "transform", title: "cleaned", op: "clean", pattern: "", regex: false, ignore_case: false,
                    replacement: "", length: 200, table: [], fallback: "original", values: {}, x: 340, y: 360 },
                  { id: "m1", type: "module", template: "contract_clauses", x: 680, y: 70 },
                  { id: "k1", type: "calc", title: "alerts", formula: "arrotonda(somma(automatic_renewal, penalties, " +
                                                                      "exclusivity, unlimited_liability), 1)",
                    inputs: ["automatic_renewal", "penalties", "exclusivity", "unlimited_liability"], values: {}, x: 1020, y: 70 },
                  { id: "c1", type: "condition", op: "gte", value: 1.5, x: 1020, y: 360 },
                  { id: "g1", type: "llm", title: "to_renegotiate", model: "", max_tokens: 500, temperature: 0.2, reasoning: false, values: {},
                    system: "You are a legal advisor for small companies. Write in English, in short points, quoting the " +
                            "text of the contract.",
                    prompt: "List the clauses of the contract with {{counterparty}} to renegotiate and explain why in " +
                            "one line. Flagged by the automatic check (probability from 0 to 1): automatic renewal " +
                            "{{automatic_renewal}}, penalties {{penalties}}, exclusivity {{exclusivity}}, liability " +
                            "without a cap {{unlimited_liability}}.\n\nContract:\n{{contract}}", x: 1360, y: 360 },
                  { id: "u1", type: "merge", title: "note", mode: "text", inputs: [], values: {}, template: "{{points}}", x: 1700, y: 360 },
                  { id: "o1", type: "output", file: "", format: "csv", columns: ["counterparty", "alerts", "risk", "note"],
                    values: {}, x: 2020, y: 200 }],
          links: [lk("start", "contract", "t1", "testo"), lk("start", "counterparty", "m1", "counterparty"),  // it: stored names
                  lk("t1", "testo", "m1", "contract"), lk("m1", "automatic_renewal", "k1", "automatic_renewal"),  // it: stored names
                  lk("m1", "penalties", "k1", "penalties"), lk("m1", "exclusivity", "k1", "exclusivity"),
                  lk("m1", "unlimited_liability", "k1", "unlimited_liability"), lk("k1", "risultato", "c1", "valore"),  // it: stored names
                  lk("c1", "vero", "g1", GATE), lk("start", "counterparty", "g1", "counterparty"),
                  lk("m1", "automatic_renewal", "g1", "automatic_renewal"), lk("m1", "penalties", "g1", "penalties"),
                  lk("m1", "exclusivity", "g1", "exclusivity"),
                  lk("m1", "unlimited_liability", "g1", "unlimited_liability"), lk("t1", "testo", "g1", "contract"),  // it: stored names
                  lk("g1", "testo", "u1", "points"), lk("start", "counterparty", "o1", "counterparty"),  // it: stored names
                  lk("k1", "risultato", "o1", "alerts"), lk("m1", "risk", "o1", "risk"), lk("u1", "testo", "o1", "note")] },  // it: stored names
  sample: { counterparty: "Alpha Cloud Services Ltd",
            contract: "Art. 3 - Term. The contract lasts 24 months and renews automatically for another 24 months unless " +
                      "notice is sent by registered mail at least 180 days before it expires.\nArt. 5 - Withdrawal. In " +
                      "case of early withdrawal the Customer pays a penalty equal to the remaining fees until the end of " +
                      "the term.\nArt. 7 - Exclusivity. The Customer undertakes not to use similar services of other " +
                      "suppliers for the whole term.\nArt. 9 - Liability. The Customer is liable for any damage caused " +
                      "to the Supplier's systems." },
  csv: [["counterparty", "contract"],
        ["Alpha Cloud Services Ltd", "The contract lasts 24 months and renews automatically unless notice is given 180 " +
                                     "days before. In case of early withdrawal the Customer pays all the remaining fees. " +
                                     "The Customer cannot use similar services of other suppliers."],
        ["Beta Cleaning", "Monthly service, it can be cancelled at any time with 30 days' notice, at no cost. Liability " +
                          "of each party limited to one year of fees."],
        ["Gamma Consulting", "Assignment of 6 months. The Customer is liable without limits for any damage, direct or " +
                             "indirect, suffered by the Consultant."]],
}, {
  added: 2,
  title: "Qualify sales leads",
  what: "The module reads the request that arrived from the site and measures interest, budget, who decides and the " +
        "timing; Calculate gives a score from 0 to 100. Switch on the timing: who wants to buy now goes to the CRM with " +
        "an HTTP request, who is thinking of the next months ends up in the list to call back, the exploratory leads " +
        "stop there.",
  rule: "Switch on a choice (now / quarter / exploring); Calculate: interest × 30 + budget × 25 + decision_maker × 15",
  templates: [
    { name: "sales_lead", description: "Qualifies a sales request", state_format: "text",
      input: "Request from {{company}} (industry {{industry}}):\n{{message}}",
      questions: [q.rate("interest", "How concrete is the interest?", { cold: "asks only for general information",
                                                                        warm: "is evaluating the product",
                                                                        hot: "wants to buy or asks for a quote" }),
                  q.yes("budget", "Does it mention a budget or an expected expense?"),
                  q.yes("decision_maker", "Does it say who decides the purchase, or is the writer the one who decides?"),
                  q.pick("timing", "When are they thinking of buying?", { now: "within a month",
                                                                          quarter: "in the next few months",
                                                                          exploring: "no date, just looking around" })] },
  ],
  flow: { name: "example_leads", description: "Score of the leads, the hottest to the CRM and the others to call back",
          inputs: ["company", "industry", "message"],
          nodes: [{ id: "start", type: "start", x: 40, y: 200 }, { id: "m1", type: "module", template: "sales_lead", x: 340, y: 200 },
                  { id: "k1", type: "calc", title: "total_score", formula: "arrotonda(interest * 30 + budget * 25 + " +
                                                                           "decision_maker * 15, 0)",
                    inputs: ["interest", "budget", "decision_maker"], values: {}, x: 700, y: 400 },
                  { id: "s1", type: "switch", title: "timing", cases: ["now", "quarter", "exploring"], x: 700, y: 70 },
                  { id: "h1", type: "http", title: "crm", method: "POST", url: "https://httpbin.org/post", params: [], headers: [], body_type: "json",
                    body: "{\n  \"company\": \"{{company}}\",\n  \"industry\": \"{{industry}}\",\n  \"total_score\": " +
                          "\"{{total_score}}\",\n  \"message\": \"{{message}}\"\n}",
                    form: [], extract: [["registered_company", "json.company"]], values: {}, timeout: 20, x: 1060, y: 40 },
                  { id: "o1", type: "output", file: "", format: "csv",
                    columns: ["company", "industry", "total_score", "timing"], values: {}, x: 1060, y: 400 }],
          links: [lk("start", "company", "m1", "company"), lk("start", "industry", "m1", "industry"),
                  lk("start", "message", "m1", "message"), lk("m1", "interest", "k1", "interest"),
                  lk("m1", "budget", "k1", "budget"), lk("m1", "decision_maker", "k1", "decision_maker"),
                  lk("m1", "timing", "s1", "valore"), lk("s1", "now", "h1", GATE), lk("start", "company", "h1", "company"),  // it: stored names
                  lk("start", "industry", "h1", "industry"), lk("k1", "risultato", "h1", "total_score"),
                  lk("start", "message", "h1", "message"), lk("s1", "quarter", "o1", GATE),
                  lk("start", "company", "o1", "company"), lk("start", "industry", "o1", "industry"),
                  lk("k1", "risultato", "o1", "total_score"), lk("m1", "timing", "o1", "timing")] },
  sample: { company: "Morris Workshops", industry: "metalworking",
            message: "I am the purchasing manager: we need the management software for 25 workstations by the end of the " +
                     "month, budget around 15,000 euros. Can you send us a quote?" },
  csv: [["company", "industry", "message"],
        ["Morris Workshops", "metalworking", "We need the management software for 25 workstations by the end of the " +
                                             "month, budget 15,000 euros. I decide, send us a quote."],
        ["Laurie Partners", "accountants", "We are considering changing software next year, can you send us a brochure?"],
        ["Bio Market", "food", "We would like to know the prices for three shops, we are thinking of starting in spring."]],
}, {
  added: 2,
  title: "Analyze customer comments",
  what: "The module reads the comment with the rating and tells the topic, the sentiment and whether the customer should " +
        "be contacted again. Transform text, with a conversion table, takes the topic to the right department; if the " +
        "customer should be contacted again, an HTTP request creates the task in the management software. Save results " +
        "records every comment: with a CSV of comments it is a complete analysis.",
  rule: "Transform text: table topic → department; condition contact_again ≥ 0.5 before the HTTP request",
  templates: [
    { name: "customer_feedback", description: "Reads a comment with the rating of the customer", state_format: "text",
      input: "Comment by {{customer}} (rating {{rating}} out of 10):\n{{comment}}",
      questions: [q.pick("topic", "What is it mostly about?", { product: "quality and defects",
                                                                price: "cost and value for money",
                                                                delivery: "shipping and times", support: "customer service" }),
                  q.rate("sentiment", "Which sentiment does it express?", { negative: "disappointed or angry",
                                                                            neutral: "neither happy nor unhappy",
                                                                            positive: "satisfied" }),
                  q.yes("contact_again", "Should the customer be contacted again?",
                        "has an open problem or may leave", "is satisfied or nothing else is needed")] },
  ],
  flow: { name: "example_feedback", description: "Topic, sentiment and department of every comment, and a task for who " +
                                                 "should be contacted again",
          inputs: ["customer", "rating", "comment"],
          nodes: [{ id: "start", type: "start", x: 40, y: 200 }, { id: "m1", type: "module", template: "customer_feedback", x: 340, y: 200 },
                  { id: "t1", type: "transform", title: "department", op: "map", pattern: "", regex: false, ignore_case: true,
                    replacement: "", length: 200,
                    table: [["product", "quality"], ["price", "sales"], ["delivery", "logistics"], ["support", "customer care"]],
                    fallback: "original", values: {}, x: 700, y: 360 },
                  { id: "c1", type: "condition", op: "gte", value: 0.5, x: 700, y: 40 },
                  { id: "h1", type: "http", title: "task", method: "POST", url: "https://httpbin.org/post", params: [],
                    headers: [], body_type: "json",
                    body: "{\n  \"task\": \"contact again\",\n  \"customer\": \"{{customer}}\",\n  \"department\": " +
                          "\"{{department}}\",\n  \"comment\": \"{{comment}}\"\n}",
                    form: [], extract: [], values: {}, timeout: 20, x: 1040, y: 40 },
                  { id: "o1", type: "output", file: "", format: "csv",
                    columns: ["customer", "rating", "topic", "department", "sentiment"], values: {}, x: 1040, y: 360 }],
          links: [lk("start", "customer", "m1", "customer"), lk("start", "rating", "m1", "rating"),
                  lk("start", "comment", "m1", "comment"), lk("m1", "topic", "t1", "testo"),  // it: stored names
                  lk("m1", "contact_again", "c1", "valore"), lk("c1", "vero", "h1", GATE),  // it: stored names
                  lk("start", "customer", "h1", "customer"), lk("t1", "testo", "h1", "department"),  // it: stored names
                  lk("start", "comment", "h1", "comment"), lk("start", "customer", "o1", "customer"),
                  lk("start", "rating", "o1", "rating"), lk("m1", "topic", "o1", "topic"),
                  lk("t1", "testo", "o1", "department"), lk("m1", "sentiment", "o1", "sentiment")] },  // it: stored names
  sample: { customer: "Ellen Bass", rating: "3", comment: "The parcel arrived a week late and nobody told me. I don't " +
                                                          "know if I will order again." },
  csv: [["customer", "rating", "comment"],
        ["Ellen Bass", "3", "The parcel arrived a week late and nobody told me."],
        ["George Pine", "9", "Excellent product, exactly like in the photo. I would buy it again."],
        ["Sarah Ville", "5", "Good, but it costs a lot more than the competitors."],
        ["Andrew Coast", "2", "I called support three times about a defect and nobody called me back."]],
}, {
  added: 2,
  title: "Handle messages in other languages",
  what: "The first module recognizes the language; if it is not English, an LLM translates the message. Merge, in the " +
        "“first available” mode, passes on the translation or, if the LLM was skipped, the original message: so the " +
        "customer service module of the first example always works in English.",
  rule: "Condition on a choice: language ≠ english; Merge takes the first input that arrived (translation, otherwise original)",
  templates: [
    { name: "message_language", description: "Recognizes the language of a message", state_format: "text", input: "{{message}}",
      questions: [q.pick("language", "In which language is the message written?",
                         { english: "written in English", italian: "written in Italian", german: "written in German",
                           french: "written in French", spanish: "written in Spanish" })] },
    GUIDE_EXAMPLES[0].templates[0],
  ],
  flow: { name: "example_multilingual", description: "Translates the foreign messages and sorts them like the English ones",
          inputs: ["customer", "plan", "message"],
          nodes: [{ id: "start", type: "start", x: 40, y: 200 }, { id: "m1", type: "module", template: "message_language", x: 340, y: 40 },
                  { id: "c1", type: "condition", op: "ne", value: "english", x: 680, y: 40 },
                  { id: "g1", type: "llm", title: "translation", model: "", max_tokens: 600, temperature: 0, reasoning: false, values: {},
                    system: "Translate into English. Reply only with the translation, without comments.", prompt: "{{message}}", x: 1000, y: 40 },
                  { id: "u1", type: "merge", title: "message_en", mode: "first", inputs: ["translated", "original_message"],
                    template: "", values: {}, x: 1340, y: 200 },
                  { id: "m2", type: "module", template: "customer_support", x: 1680, y: 200 },
                  { id: "o1", type: "output", file: "", format: "csv",
                    columns: ["customer", "language", "department", "urgency", "message_en"], values: {}, x: 2020, y: 200 }],
          links: [lk("start", "message", "m1", "message"), lk("m1", "language", "c1", "valore"),  // it: stored names
                  lk("c1", "vero", "g1", GATE), lk("start", "message", "g1", "message"),
                  lk("g1", "testo", "u1", "translated"), lk("start", "message", "u1", "original_message"),  // it: stored names
                  lk("start", "customer", "m2", "customer"), lk("start", "plan", "m2", "plan"),
                  lk("u1", "valore", "m2", "message"), lk("start", "customer", "o1", "customer"),  // it: stored names
                  lk("m1", "language", "o1", "language"), lk("m2", "department", "o1", "department"),
                  lk("m2", "urgency", "o1", "urgency"), lk("u1", "valore", "o1", "message_en")] },  // it: stored names
  sample: { customer: "Mario Rossi", plan: "Premium", message: "Mi avete addebitato due volte la carta questo mese, " +  // it: stored names
                                                               "rivoglio i soldi il prima possibile." },  // it: stored names
  csv: [["customer", "plan", "message"],
        ["Mario Rossi", "Premium", "Mi avete addebitato due volte la carta questo mese, rivoglio i soldi il prima possibile."],  // it: stored names
        ["Klaus Weber", "Basic", "Seit gestern funktioniert der Dienst nicht mehr, bitte helfen Sie mir."],
        ["Marie Dubois", "Basic", "Je voudrais connaître vos offres pour passer à l'abonnement Premium."],  // it: stored names
        ["John Smith", "Premium", "You charged me twice for the subscription, I want my money back."]],
}]));
