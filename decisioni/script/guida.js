// ---------- guide: ready-made examples to create with one click
// Written in English; their names and texts in the other languages are in lingue/<code>/data/page_guida.json (guideData)
// @words page_guida
const guideData = (data) => deep(data, WORDS_page_guida[language] || {});
const lk = (from, output, to, input) => ({ from, output, to, input });
const q = {
  yes: (name, instructions, if_true, if_false) => ({ type: "predicate", name, instructions, ...(if_true && { if_true }), ...(if_false && { if_false }) }),
  pick: (name, instructions, options) => ({ type: "choice", name, instructions,
    choices: Object.entries(options).map(([value, description]) => ({ value, description })) }),
  rate: (name, instructions, levels) => ({ type: "score", name, instructions,
    levels: Object.entries(levels).map(([label, description]) => ({ label, description })) }),
};
const GUIDE_EXAMPLES = guideData([
  {
    title: "Sorting customer messages",
    what: "The first module finds department and urgency; only if the department is billing a second module evaluates the refund, receiving department and urgency as variables.",
    rule: "Condition on a choice: department = billing",
    templates: [
      { name: "customer_support", description: "Sorts customer messages", state_format: "text",
        input: "Message from customer {{customer}} ({{plan}} plan):\n{{message}}",
        questions: [q.yes("angry", "Is the customer angry?"),
                    q.yes("refund", "Is the customer asking for a refund?", "explicitly asks for the money back", "reports a problem without asking for money"),
                    q.pick("department", "Which department should the message go to?", { billing: "payment problems and charges", technical: "faults and malfunctions", sales: "new purchases and offers" }),
                    q.rate("urgency", "How urgent is the request?", { low: "it can wait", medium: "within a few days", high: "to be handled at once" })] },
      { name: "example_refunds", description: "Evaluates refund requests", state_format: "text",
        input: "Refund request from {{customer}} (department {{department}}, urgency {{urgency}}):\n{{message}}",
        questions: [q.yes("owed", "Is the refund owed?", "there is a wrong or double charge", "the customer paid the right amount"),
                    q.pick("refund_method", "What is the best way to refund?", { reversal: "cancel the charge", transfer: "give the money back by bank transfer", credit: "credit on next month" })] },
    ],
    flow: { name: "example_routing", description: "Sorts the messages and evaluates the refunds of billing",
            inputs: ["customer", "plan", "message"],
            nodes: [{ id: "start", type: "start", x: 40, y: 70 }, { id: "m1", type: "module", template: "customer_support", x: 340, y: 70 },
                    { id: "c1", type: "condition", op: "eq", value: "billing", x: 680, y: 70 },
                    { id: "m2", type: "module", template: "example_refunds", x: 980, y: 70 }],
            links: [lk("start", "customer", "m1", "customer"), lk("start", "plan", "m1", "plan"), lk("start", "message", "m1", "message"),
                    lk("m1", "department", "c1", "valore"), lk("c1", "vero", "m2", GATE), lk("start", "customer", "m2", "customer"), // it: stored names
                    lk("m1", "department", "m2", "department"), lk("m1", "urgency", "m2", "urgency"), lk("start", "message", "m2", "message")] },
    sample: { customer: "John Smith", plan: "Premium", message: "You charged me twice for this month's subscription, I want my money back." },
    csv: [["customer", "plan", "message"],
          ["John Smith", "Premium", "You charged me twice for the subscription, I want my money back."],
          ["Jane White", "Basic", "I would like to know the offers for moving to the Premium plan."],
          ["Luke Green", "Premium", "The service has not been working since last night, help!"],
          ["Paula Black", "Basic", "I received an invoice with a higher amount than usual."]],
  },
  {
    title: "Replying to negative reviews",
    what: "The first module reads the review; if it is negative, a second module decides the priority and who must reply, already knowing what the customer is complaining about.",
    rule: "Condition on a yes/no: positive < 0.5",
    templates: [
      { name: "review", description: "Reads a review", state_format: "text",
        input: "Review of the product {{product}}:\n{{review_text}}",
        questions: [q.yes("positive", "Is the review positive?"),
                    q.rate("rating", "What rating would it give the product?", { "1": "terrible", "2": "poor", "3": "average", "4": "good", "5": "excellent" }),
                    q.pick("topic", "What is it mainly about?", { quality: "defects or merits of the product", price: "cost and value for money", shipping: "delivery and packaging", support: "customer service" })] },
      { name: "negative_review", description: "Decides how to reply to a negative review", state_format: "text",
        input: "Negative review of the product {{product}}, the customer complains about: {{topic}}.\n{{review_text}}",
        questions: [q.rate("priority", "With what priority should we reply?", { low: "a polite reply is enough", medium: "within two days", high: "a customer to win back at once" }),
                    q.pick("who", "Who must reply?", { support: "problems of use and service", logistics: "delivery and packaging", quality: "defects of the product" }),
                    q.yes("refund", "Does the customer expect a refund or a replacement?")] },
    ],
    flow: { name: "example_reviews", description: "Evaluates the reviews and prepares the reply to the negative ones",
            inputs: ["product", "review_text"],
            nodes: [{ id: "start", type: "start", x: 40, y: 70 }, { id: "m1", type: "module", template: "review", x: 340, y: 70 },
                    { id: "c1", type: "condition", op: "lt", value: 0.5, x: 680, y: 70 },
                    { id: "m2", type: "module", template: "negative_review", x: 980, y: 70 }],
            links: [lk("start", "product", "m1", "product"), lk("start", "review_text", "m1", "review_text"), lk("m1", "positive", "c1", "valore"), // it: input name
                    lk("c1", "vero", "m2", GATE), lk("start", "product", "m2", "product"), lk("m1", "topic", "m2", "topic"),
                    lk("start", "review_text", "m2", "review_text")] },
    sample: { product: "X2 headphones", review_text: "They arrived in a broken box and one earphone does not work. Very disappointed." },
    csv: [["product", "review_text"],
          ["X2 headphones", "They arrived in a broken box and one earphone does not work. Very disappointed."],
          ["X2 headphones", "Fantastic sound and endless battery, I recommend them."],
          ["Trek backpack", "It costs too much for what it offers, the seams have already come open."],
          ["Trek backpack", "Comfortable and roomy, very fast shipping."]],
  },
  {
    title: "Choosing which candidates to call",
    what: "The first module evaluates the resume; from the intermediate level up a second module proposes the type of interview, receiving experience and area.",
    rule: "Condition on a score: experience ≥ 1 (at least intermediate)",
    templates: [
      { name: "application", description: "Evaluates a resume for a role", state_format: "text",
        input: "Application for the role of {{role}}:\n{{resume}}",
        questions: [q.yes("suitable", "Is the profile suitable for the role?"),
                    q.rate("experience", "What level of experience does it show?", { junior: "less than two years", intermediate: "from two to five years", senior: "more than five years" }),
                    q.pick("area", "In which area is it strongest?", { engineering: "technical skills", commercial: "sales and customers", management: "organization and people" })] },
      { name: "interview", description: "Proposes the right interview", state_format: "text",
        input: "Candidate of {{experience}} level, strong in the {{area}} area, for the role of {{role}}:\n{{resume}}",
        questions: [q.pick("interview_type", "Which interview should come first?", { technical: "practical test of the skills", motivational: "getting to know them and their motivation" }),
                    q.yes("urgent", "Should they be called at once, before other candidates?")] },
    ],
    flow: { name: "example_applications", description: "Evaluates the resumes and proposes the interview to the experienced profiles",
            inputs: ["role", "resume"],
            nodes: [{ id: "start", type: "start", x: 40, y: 70 }, { id: "m1", type: "module", template: "application", x: 340, y: 70 },
                    { id: "c1", type: "condition", op: "gte", value: 1, x: 680, y: 70 },
                    { id: "m2", type: "module", template: "interview", x: 980, y: 70 }],
            links: [lk("start", "role", "m1", "role"), lk("start", "resume", "m1", "resume"), lk("m1", "experience", "c1", "valore"), // it: input name
                    lk("c1", "vero", "m2", GATE), lk("m1", "experience", "m2", "experience"), lk("m1", "area", "m2", "area"),
                    lk("start", "role", "m2", "role"), lk("start", "resume", "m2", "resume")] },
    sample: { role: "backend developer", resume: "Seven years as a Python and Go developer in e-commerce companies, I lead a team of four people." },
    csv: [["role", "resume"],
          ["backend developer", "Seven years as a Python and Go developer, I lead a team of four people."],
          ["backend developer", "Recent graduate in computer science, six-month internship in Java."],
          ["sales representative", "Four years of B2B sales in the software sector, targets always exceeded."]],
  },
]);
// fourth example: the same module as the first one, then a POST request to a web service
GUIDE_EXAMPLES.push(guideData({
  title: "Opening a ticket on another service",
  what: "The module sorts the message; if the urgency is at least medium, an HTTP request sends customer, department and urgency to a " +
        "web service and reads its response. Here the service is httpbin.org, which sends back what it receives: " +
        "put the address of your ticket system there.",
  rule: "Condition on a score: urgency ≥ 1 (at least medium), then POST with a JSON body",
  templates: [GUIDE_EXAMPLES[0].templates[0]],
  flow: { name: "example_ticket", description: "Sends to a web service the messages of at least medium urgency",
          inputs: ["customer", "plan", "message"],
          nodes: [{ id: "start", type: "start", x: 40, y: 70 }, { id: "m1", type: "module", template: "customer_support", x: 340, y: 70 },
                  { id: "c1", type: "condition", op: "gte", value: 1, x: 680, y: 70 },
                  { id: "h1", type: "http", title: "ticket", method: "POST", url: "https://httpbin.org/post",
                    params: [["source", "{{plan|url}}"]], headers: [["X-Customer", "{{customer|base64}}"]], body_type: "json",
                    body: '{\n  "customer": "{{customer}}",\n  "department": "{{department}}",\n  "urgency": "{{urgency}}",\n  "message": "{{message}}"\n}',
                    form: [], extract: [["received_department", "json.department"], ["customer_base64", "headers.X-Customer"]], values: {}, timeout: 20,
                    x: 980, y: 70 }],
          links: [lk("start", "customer", "m1", "customer"), lk("start", "plan", "m1", "plan"), lk("start", "message", "m1", "message"),
                  lk("m1", "urgency", "c1", "valore"), lk("c1", "vero", "h1", GATE), lk("start", "customer", "h1", "customer"), // it: stored names
                  lk("start", "plan", "h1", "plan"), lk("m1", "department", "h1", "department"), lk("m1", "urgency", "h1", "urgency"),
                  lk("start", "message", "h1", "message")] },
  sample: { customer: "Zoë Green", plan: "Premium", message: "The service has not been working since last night and I have a presentation in an hour, help!" },
  csv: [["customer", "plan", "message"],
        ["Zoë Green", "Premium", "The service has not been working since last night and I have a presentation in an hour, help!"],
        ["Jane White", "Basic", "When is the new catalog coming out? No hurry."],
        ["Paula Black", "Basic", "You charged me twice, I want my money back at once."]],
}));
// more examples: a chain of three modules, the two branches true/false, two modules in parallel, a condition on the outcome of an HTTP request
GUIDE_EXAMPLES.push(...guideData([{
  title: "Handling the returns of an online shop",
  what: "Three modules in a row: the first one understands why the customer returns the product, the second one decides the outcome knowing the " +
        "reason, the third one chooses with what priority and how to reply knowing the outcome.",
  rule: "No condition: every module receives the answers of the previous one (reason → outcome → contact)",
  templates: [
    { name: "return_reason", description: "Understands why the customer returns a product", state_format: "text",
      input: "Return request for the product {{product}} (order {{order}}):\n{{request}}",
      questions: [q.pick("reason", "Why does the customer want to return the product?", { faulty: "it does not work or it broke by itself", wrong_item: "the item that arrived is not the one ordered",
                                                                                          damaged: "it was damaged during shipping", change_of_mind: "the customer changed their mind" }),
                  q.yes("used", "Has the product already been used?", "the customer says they used or assembled it", "it is still in its box or never used")] },
    { name: "return_outcome", description: "Decides how to close a return", state_format: "text",
      input: "Return of the product {{product}}. Reason: {{reason}}. Already used: {{used}}.\n{{request}}",
      questions: [q.pick("outcome", "How should the return be closed?", { refund: "give the money back", exchange: "send a new identical product",
                                                                          voucher: "offer a voucher to spend in the shop", refusal: "the return cannot be accepted" }),
                  q.pick("shipping", "Who pays for the return shipping?", { shop: "the mistake was made by the shop or by the courier", customer: "the customer changed their mind" })] },
    { name: "return_contact", description: "Chooses priority and channel of the reply to the customer", state_format: "text",
      input: "Return of the product {{product}} closed with outcome {{outcome}}, shipping paid by: {{shipping}}.\n{{request}}",
      questions: [q.rate("priority", "With what priority should we reply to the customer?", { low: "within a week", medium: "within two days", high: "this very day" }),
                  q.pick("channel", "What is the best way to reply?", { email: "an email is enough", phone: "a phone call is better", chat: "a quick reply in chat" })] },
  ],
  flow: { name: "example_returns", description: "Reason, outcome and reply for the return requests",
          inputs: ["order", "product", "request"],
          nodes: [{ id: "start", type: "start", x: 40, y: 70 }, { id: "m1", type: "module", template: "return_reason", x: 340, y: 70 },
                  { id: "m2", type: "module", template: "return_outcome", x: 680, y: 70 },
                  { id: "m3", type: "module", template: "return_contact", x: 1020, y: 70 }],
          links: [lk("start", "order", "m1", "order"), lk("start", "product", "m1", "product"), lk("start", "request", "m1", "request"),
                  lk("m1", "reason", "m2", "reason"), lk("m1", "used", "m2", "used"),
                  lk("start", "product", "m2", "product"), lk("start", "request", "m2", "request"),
                  lk("m2", "outcome", "m3", "outcome"), lk("m2", "shipping", "m3", "shipping"),
                  lk("start", "product", "m3", "product"), lk("start", "request", "m3", "request")] },
  sample: { order: "A-10482", product: "Vortex blender", request: "The blender stopped after two days and smells of burning. I would like my money back." },
  csv: [["order", "product", "request"],
        ["A-10482", "Vortex blender", "The blender stopped after two days and smells of burning. I would like my money back."],
        ["A-10511", "Corsa shoes size 42", "I ordered size 42 but size 44 arrived. Can you send me the right size?"],
        ["A-10533", "Arco lamp", "The lamp is beautiful but it does not look right in my living room, I would like to return it."],
        ["A-10560", "set of glasses", "The parcel arrived crushed and three glasses are broken."]],
}, {
  title: "Moderating the comments of a blog",
  what: "The first module checks the comment. If it is offensive, a module chooses the reason for removing it; if it is not, " +
        "another module decides whether the editors should reply. At every run only one of the two starts.",
  rule: "Condition on a yes/no with two branches: offensive ≥ 50%, true → removal, false → reply",
  templates: [
    { name: "comment_check", description: "Checks a comment before it is published", state_format: "text",
      input: "Comment below the article “{{article}}”:\n{{comment}}",
      questions: [q.yes("offensive", "Does the comment contain insults, threats or vulgar words?"),
                  q.yes("spam", "Is the comment advertising or spam?")] },
    { name: "comment_removal", description: "Explains why a comment must be removed", state_format: "text",
      input: "Offensive comment below the article “{{article}}”:\n{{comment}}",
      questions: [q.pick("reason", "For what reason must it be removed?", { insults: "it offends the author or other readers", threats: "it threatens someone",
                                                                            discrimination: "it attacks a group of people", vulgarity: "vulgar words without personal attacks" }),
                  q.yes("block_user", "Should the user be blocked?", "the comment is serious or threatening", "removing the comment is enough")] },
    { name: "comment_reply", description: "Decides whether the editors should reply to a comment", state_format: "text",
      input: "Comment below the article “{{article}}”:\n{{comment}}",
      questions: [q.pick("comment_type", "What type of comment is it?", { question: "it asks for a clarification", criticism: "it points out a mistake or disagrees",
                                                                          compliment: "it appreciates the article", other: "none of the above" }),
                  q.yes("reply_needed", "Should the editors reply?", "there is a question or a well-founded criticism", "no reply is needed")] },
  ],
  flow: { name: "example_moderation", description: "Removes the offensive comments and points out those to reply to",
          inputs: ["article", "comment"],
          nodes: [{ id: "start", type: "start", x: 40, y: 200 }, { id: "m1", type: "module", template: "comment_check", x: 340, y: 200 },
                  { id: "c1", type: "condition", op: "gte", value: 0.5, x: 680, y: 200 },
                  { id: "m2", type: "module", template: "comment_removal", x: 980, y: 40 },
                  { id: "m3", type: "module", template: "comment_reply", x: 980, y: 400 }],
          links: [lk("start", "article", "m1", "article"), lk("start", "comment", "m1", "comment"), lk("m1", "offensive", "c1", "valore"), // it: input name
                  lk("c1", "vero", "m2", GATE), lk("start", "article", "m2", "article"), lk("start", "comment", "m2", "comment"),
                  lk("c1", "falso", "m3", GATE), lk("start", "article", "m3", "article"), lk("start", "comment", "m3", "comment")] },
  sample: { article: "The new bike lanes in the city center", comment: "You are all incompetent, whoever wrote this stuff should be ashamed." },
  csv: [["article", "comment"],
        ["The new bike lanes in the city center", "You are all incompetent, whoever wrote this stuff should be ashamed."],
        ["The new bike lanes in the city center", "When does the stretch on Main Street open? The article does not make it clear."],
        ["The Saturday market", "Wonderful article, I will certainly go there with the children."],
        ["The Saturday market", "The time is wrong: the market closes at 1 pm, not at 2 pm."]],
}, {
  title: "Assigning the IT support tickets",
  what: "Two modules read the ticket at the same time: one chooses the category, the other measures how many people it blocks. " +
        "A third module waits for both answers and chooses the team and the deadline.",
  rule: "No condition: ticket_category and ticket_impact start together, ticket_assignment uses the answers of both",
  templates: [
    { name: "ticket_category", description: "Recognizes what problem a ticket is about", state_format: "text",
      input: "Ticket opened by {{user}}:\n{{ticket}}",
      questions: [q.pick("category", "What problem is it?", { hardware: "PCs, printers and phones", software: "programs and updates",
                                                              network: "Wi-Fi, VPN and Internet", access: "passwords and permissions" })] },
    { name: "ticket_impact", description: "Measures how many people a problem blocks", state_format: "text",
      input: "Ticket opened by {{user}}:\n{{ticket}}",
      questions: [q.rate("impact", "How many people are affected?", { one: "only the person who opened the ticket", office: "an office or a group", company: "the whole company" }),
                  q.yes("blocking", "Does the problem prevent people from working?", "nobody can work until it is solved", "people work all the same, even if it is annoying")] },
    { name: "ticket_assignment", description: "Chooses team and deadline of a ticket", state_format: "text",
      input: "Ticket of {{user}}. Category: {{category}}. People affected: {{impact}}. Blocks the work: {{blocking}}.\n{{ticket}}",
      questions: [q.pick("team", "Which team should it be assigned to?", { helpdesk: "first response and simple problems", sysadmins: "servers, network and permissions",
                                                                           supplier: "the support of the supplier is needed" }),
                  q.rate("deadline", "By when must it be solved?", { week: "within a week", day: "by tomorrow", hour: "within an hour" })] },
  ],
  flow: { name: "example_it_ticket", description: "Category and impact in parallel, then team and deadline",
          inputs: ["user", "ticket"],
          nodes: [{ id: "start", type: "start", x: 40, y: 220 }, { id: "m1", type: "module", template: "ticket_category", x: 340, y: 40 },
                  { id: "m2", type: "module", template: "ticket_impact", x: 340, y: 360 },
                  { id: "m3", type: "module", template: "ticket_assignment", x: 720, y: 200 }],
          links: [lk("start", "user", "m1", "user"), lk("start", "ticket", "m1", "ticket"),
                  lk("start", "user", "m2", "user"), lk("start", "ticket", "m2", "ticket"),
                  lk("m1", "category", "m3", "category"), lk("m2", "impact", "m3", "impact"), lk("m2", "blocking", "m3", "blocking"),
                  lk("start", "user", "m3", "user"), lk("start", "ticket", "m3", "ticket")] },
  sample: { user: "g.smith (accounting)", ticket: "Since this morning nobody in accounting can get into the management system: it says that the password has expired." },
  csv: [["user", "ticket"],
        ["g.smith (accounting)", "Since this morning nobody in accounting can get into the management system: it says that the password has expired."],
        ["m.brown (sales)", "The printer on the second floor leaves lines on the sheets. It can still be used, but it looks bad."],
        ["r.green (logistics)", "The VPN does not connect from any office, we are all stuck."],
        ["l.white (marketing)", "I would like to install the new version of the graphics program, when you have time."]],
}, {
  title: "Recording the bookings of a restaurant",
  what: "An HTTP request records the booking in the management system; only if the system replies ok, a module reads the request " +
        "and chooses the table, how to confirm and whether to warn the kitchen. httpbin.org always replies 200: to see " +
        "the false branch change the address to https://httpbin.org/status/500.",
  rule: "Condition on the ok output of the HTTP request: ok = yes",
  templates: [
    { name: "table_confirmation", description: "Prepares the confirmation of a recorded booking", state_format: "text",
      input: "Booking of {{customer}} for {{day}}, already recorded in the management system:\n{{request}}",
      questions: [q.rate("table_size", "Which table should be prepared?", { small: "one or two people", mid_size: "from three to six people", large: "seven people or more" }),
                  q.pick("channel", "How should we confirm to the customer?", { sms: "a short message on the phone", email: "a written confirmation with the details",
                                                                               phone: "a call, for the special requests" }),
                  q.yes("kitchen", "Should the kitchen be warned before the service?", "there are allergies, intolerances or requests about the menu", "no request for the kitchen")] },
  ],
  flow: { name: "example_bookings", description: "Records the bookings in the management system and prepares the confirmation",
          inputs: ["customer", "day", "request"],
          nodes: [{ id: "start", type: "start", x: 40, y: 70 },
                  { id: "h1", type: "http", title: "booking_system", method: "POST", url: "https://httpbin.org/post",
                    params: [], headers: [], body_type: "json",
                    body: '{\n  "customer": "{{customer}}",\n  "day": "{{day}}",\n  "request": "{{request}}"\n}',
                    form: [], extract: [["recorded_customer", "json.customer"]], values: {}, timeout: 20, x: 340, y: 70 },
                  { id: "c1", type: "condition", op: "eq", value: "sì", x: 740, y: 70 }, // it: stored value
                  { id: "m1", type: "module", template: "table_confirmation", x: 1040, y: 70 }],
          links: [lk("start", "customer", "h1", "customer"), lk("start", "day", "h1", "day"), lk("start", "request", "h1", "request"),
                  lk("h1", "ok", "c1", "valore"), lk("c1", "vero", "m1", GATE), // it: stored names
                  lk("start", "customer", "m1", "customer"), lk("start", "day", "m1", "day"), lk("start", "request", "m1", "request")] },
  sample: { customer: "Julia Marsh", day: "Saturday 14", request: "We would like a table for two for dinner, around 8:30 pm. My wife is celiac." },
  csv: [["customer", "day", "request"],
        ["Julia Marsh", "Saturday 14", "We would like a table for two for dinner, around 8:30 pm. My wife is celiac."],
        ["Smith Studio", "Friday 13", "We are nine colleagues for a business lunch, we need a single table."],
        ["Paul Rivers", "Sunday 15", "A table for four for lunch, with a high chair for the child."]],
}]));

// the tools without models: Transform text, Calculate, Switch and Merge around the two modules of the first example
GUIDE_EXAMPLES.push(guideData({
  title: "Preparing a case: extract, calculate, sort, sum up",
  what: "Transform text extracts the order number from the message; the module sorts it; Calculate gives a priority from urgency and " +
        "refund; Switch sends only billing to the module of the refunds; Merge composes a recap even when the " +
        "branch of the refunds is skipped, and Save results writes it to a file on the PC.",
  rule: "Switch on the department (one branch per option) and Merge, which runs even with a skipped branch",
  templates: [GUIDE_EXAMPLES[0].templates[0], GUIDE_EXAMPLES[0].templates[1]],
  flow: { name: "example_tools", description: "Extracts the order, calculates the priority, sorts and saves a recap",
          inputs: ["customer", "plan", "message"],
          nodes: [{ id: "start", type: "start", x: 40, y: 70 },
                  { id: "t1", type: "transform", title: "order", op: "extract", pattern: "[A-Z]-\\d{4}", regex: false, ignore_case: false,
                    replacement: "", length: 200, table: [], fallback: "empty", values: {}, x: 340, y: 520 },
                  { id: "m1", type: "module", template: "customer_support", x: 340, y: 70 },
                  { id: "k1", type: "calc", title: "priority", formula: "arrotonda(urgency * 2 + refund, 1)", inputs: ["urgency", "refund"], values: {}, x: 700, y: 520 },
                  { id: "s1", type: "switch", title: "sort", cases: ["billing", "technical", "sales"], x: 700, y: 70 },
                  { id: "m2", type: "module", template: "example_refunds", x: 1040, y: 70 },
                  { id: "u1", type: "merge", title: "recap", mode: "text", inputs: [], values: {},
                    template: "Order {{order}}, department {{department}}, priority {{priority}}, refund: {{refund_method}}", x: 1400, y: 300 },
                  { id: "o1", type: "output", file: "", format: "csv", columns: ["order", "department", "priority", "recap"], values: {}, x: 1760, y: 300 }],
          links: [lk("start", "message", "t1", "testo"), // it: input name
                  lk("start", "customer", "m1", "customer"), lk("start", "plan", "m1", "plan"), lk("start", "message", "m1", "message"),
                  lk("m1", "urgency", "k1", "urgency"), lk("m1", "refund", "k1", "refund"), lk("m1", "department", "s1", "valore"), // it: input name
                  lk("s1", "billing", "m2", GATE), lk("start", "customer", "m2", "customer"), lk("m1", "department", "m2", "department"),
                  lk("m1", "urgency", "m2", "urgency"), lk("start", "message", "m2", "message"),
                  lk("t1", "testo", "u1", "order"), lk("m1", "department", "u1", "department"), lk("k1", "risultato", "u1", "priority"), // it: output names
                  lk("m2", "refund_method", "u1", "refund_method"),
                  lk("t1", "testo", "o1", "order"), lk("m1", "department", "o1", "department"), lk("k1", "risultato", "o1", "priority"), // it: output names
                  lk("u1", "testo", "o1", "recap")] }, // it: output name
  sample: { customer: "John Smith", plan: "Premium", message: "Order A-1042: you charged me twice, I want my money back." },
  csv: [["customer", "plan", "message"],
        ["John Smith", "Premium", "Order A-1042: you charged me twice, I want my money back."],
        ["Jane White", "Basic", "The product of order B-2201 does not turn on."],
        ["Luke Green", "Premium", "I would like to move to a higher plan, what offers do you have?"],
        ["Paula Black", "Basic", "The invoice of order C-0007 is higher than usual, can you check?"]],
}));

// the complete example: from the web request to the saved case, with Read the response too, which the others do not use
GUIDE_EXAMPLES.push(guideData({
  title: "From the web request to the saved case",
  what: "All together: Transform text extracts the order number, an HTTP request checks it on a web service and " +
        "Read the response pulls the code out of it; the module sorts the message, Calculate gives the priority, Switch sends " +
        "only billing to the refunds, Merge composes the recap and, if the priority is high, Save results writes " +
        "the case to a file on the PC. httpbin.org sends back what it receives: put your own service there.",
  rule: "Conditions on ok of the HTTP request and on the calculated priority; Merge runs even with the skipped branches",
  templates: [GUIDE_EXAMPLES[0].templates[0], GUIDE_EXAMPLES[0].templates[1]],
  flow: { name: "example_complete_case", description: "From the web request to the saved case",
          inputs: ["customer", "plan", "message"],
          nodes: [{ id: "start", type: "start", x: 40, y: 300 },
                  { id: "t1", type: "transform", title: "order", op: "extract", pattern: "[A-Z]-\\d{4}", regex: false, ignore_case: false,
                    replacement: "", length: 200, table: [], fallback: "empty", values: {}, x: 340, y: 520 },
                  { id: "h1", type: "http", title: "check", method: "GET", url: "https://httpbin.org/get",
                    params: [["order", "{{order}}"]], headers: [], body_type: "json", body: "", form: [], extract: [],
                    values: {}, timeout: 20, x: 680, y: 520 },
                  { id: "c1", type: "condition", op: "eq", value: "sì", x: 1020, y: 520 }, // it: stored value
                  { id: "p1", type: "parse", title: "reading", format: "auto", fields: [["code", "args.order"]], values: {}, x: 1320, y: 520 },
                  { id: "m1", type: "module", template: "customer_support", x: 340, y: 70 },
                  { id: "k1", type: "calc", title: "priority", formula: "arrotonda(urgency * 2 + refund, 1)", inputs: ["urgency", "refund"], values: {}, x: 700, y: 300 },
                  { id: "s1", type: "switch", title: "sort", cases: ["billing", "technical", "sales"], x: 700, y: 70 },
                  { id: "m2", type: "module", template: "example_refunds", x: 1040, y: 70 },
                  { id: "u1", type: "merge", title: "recap", mode: "text", inputs: [], values: {},
                    template: "Customer {{customer}}, order {{order}} (code read {{code}}), department {{department}}, priority {{priority}}, refund {{refund_method}}", x: 1400, y: 200 },
                  { id: "c2", type: "condition", op: "gte", value: 3, x: 1320, y: 420 },
                  { id: "o1", type: "output", file: "", format: "csv", columns: ["customer", "order", "code", "department", "priority", "recap"], values: {}, x: 1760, y: 300 }],
          links: [lk("start", "message", "t1", "testo"), lk("t1", "testo", "h1", "order"), // it: stored names
                  lk("h1", "ok", "c1", "valore"), lk("c1", "vero", "p1", GATE), lk("h1", "risposta", "p1", "testo"), // it: stored names
                  lk("start", "customer", "m1", "customer"), lk("start", "plan", "m1", "plan"), lk("start", "message", "m1", "message"),
                  lk("m1", "urgency", "k1", "urgency"), lk("m1", "refund", "k1", "refund"), lk("m1", "department", "s1", "valore"), // it: input name
                  lk("s1", "billing", "m2", GATE), lk("start", "customer", "m2", "customer"), lk("m1", "department", "m2", "department"),
                  lk("m1", "urgency", "m2", "urgency"), lk("start", "message", "m2", "message"),
                  lk("start", "customer", "u1", "customer"), lk("t1", "testo", "u1", "order"), lk("p1", "code", "u1", "code"), // it: output name
                  lk("m1", "department", "u1", "department"), lk("k1", "risultato", "u1", "priority"), lk("m2", "refund_method", "u1", "refund_method"),
                  lk("k1", "risultato", "c2", "valore"), lk("c2", "vero", "o1", GATE), // it: stored names
                  lk("start", "customer", "o1", "customer"), lk("t1", "testo", "o1", "order"), lk("p1", "code", "o1", "code"), // it: output name
                  lk("m1", "department", "o1", "department"), lk("k1", "risultato", "o1", "priority"), lk("u1", "testo", "o1", "recap")] }, // it: output names
  sample: { customer: "John Smith", plan: "Premium", message: "Order A-1042: you charged me twice, I want my money back." },
  csv: [["customer", "plan", "message"],
        ["John Smith", "Premium", "Order A-1042: you charged me twice, I want my money back."],
        ["Jane White", "Basic", "The product of order B-2201 no longer turns on."],
        ["Luke Green", "Premium", "I would like to move to a higher plan, what offers do you have?"]],
}));

// ---------- diagram of an example: drawn from the nodes and the wires of its flow, so it cannot differ from the canvas
const GMAP = { pad: 18, top: 42, gap: 48, vgap: 40, lane: 24, minW: 104, label: 92, minScale: 0.88 };
let gmapCanvas = null;
function gmapWidth(text, size, family, weight = 400) {
  // width of the text in the font of the page; without a canvas an estimate on the high side
  try {
    gmapCanvas ||= document.createElement("canvas").getContext("2d");
    const fam = getComputedStyle(document.documentElement).getPropertyValue(family).trim() || "sans-serif";
    gmapCanvas.font = `${weight} ${size}px ${fam}`;
    return gmapCanvas.measureText(text).width;
  } catch {
    return text.length * size * 0.6;
  }
}
function gmapTemplate(ex, name) {
  for (const e of [ex, ...GUIDE_EXAMPLES]) {
    const found = e.templates.find((x) => x.name === name);
    if (found) return found;
  }
  return templates[name] || null;
}
// what the map shows for an output: the names of the built-in ones are stored in Italian, the ones chosen by the user (questions,
// fields, extracted values, cases of Switch) are shown as they are
function gmapPort(n, name) {
  const own = n.type === "module" || n.type === "start" || (n.type === "switch" && name !== "altro") ||  // it: stored name of the branch
    [...(n.extract || []), ...(n.fields || [])].some((e) => (Array.isArray(e) ? e[0] : e.name) === name);
  return own ? name : portName(name);
}
function gmapRule(ex, cond) {
  // the rule as a person reads it: "department = billing", "urgency ≥ 1 (medium)", "positive < 50%"
  const src = ex.flow.links.find((l) => l.to === cond.id && l.input === "valore"); // it: input name
  if (!src) return t("to be connected");
  const from = ex.flow.nodes.find((n) => n.id === src.from);
  const qn = from?.type === "module" ? gmapTemplate(ex, from.template)?.questions.find((x) => x.name === src.output) : null;
  let value = from && from.type !== "module" && from.type !== "start" ? portName(String(cond.value)) : String(cond.value);
  if (qn?.type === "score") value = `${cond.value} (${qn.levels[Math.round(Number(cond.value))]?.label ?? "?"})`;
  else if (qn?.type === "predicate") value = `${Math.round(Number(cond.value) * 100)}%`;
  return `${from ? gmapPort(from, src.output) : src.output} ${{ gte: "≥", lt: "<", eq: "=", ne: "≠" }[cond.op] || cond.op} ${value}`;
}
function gmapHttp(n) {
  let host = n.url || "";
  try { host = new URL(n.url).host; } catch { /* address with a variable at the beginning: it stays as it is */ }
  return `${n.method || "GET"} ${host}`;
}
function gmapText(ex, n) {
  const kind = t(NODE_KIND[n.type] || n.type);
  if (n.type === "start") return { kind, lines: ex.flow.inputs.length ? [...ex.flow.inputs] : [t("no fields")], field: true };
  const name = n.type === "module" ? n.template : n.type === "condition" ? gmapRule(ex, n) : n.type === "http" ? gmapHttp(n)
    : n.title || TOOLS[n.type]?.title || n.id;
  return { kind, lines: [name], field: false };
}
function gmapNames(ex, n) {
  // what the block is called in the description in words: subject and "from ..."
  const name = gmapText(ex, n).lines[0];
  if (n.type === "start") return [t("The Input"), t("from the Input")];
  if (n.type === "module") return [t("The module {name}", { name }), t("from the module {name}", { name })];
  if (n.type === "condition") return [t("The condition “{name}”", { name }), t("from the condition “{name}”", { name })];
  if (n.type === "http") return [t("The HTTP request {name}", { name }), t("from the HTTP request {name}", { name })];
  return [t("The block {name}", { name }), t("from the block {name}", { name })];
}
function gmapLines(names) {
  // label of a wire: the names joined by commas, on several lines if it is long
  const lines = [];
  names.forEach((name, i) => {
    const piece = name + (i < names.length - 1 ? "," : "");
    const last = lines.length - 1;
    if (last >= 0 && gmapWidth(`${lines[last]} ${piece}`, 12.5, "--font-gauge", 600) <= GMAP.label) lines[last] += ` ${piece}`;
    else lines.push(piece);
  });
  return lines;
}
function gmapLayout(ex) {
  const nodes = ex.flow.nodes, ids = new Set(nodes.map((n) => n.id));
  const links = ex.flow.links.filter((l) => ids.has(l.from) && ids.has(l.to) && l.from !== l.to);
  // column = depth: the input on the left, every block after all those it receives something from
  const depth = {};
  const depthOf = (id, path = []) => {
    if (id in depth) return depth[id];
    if (path.includes(id)) return 0;
    const ins = links.filter((l) => l.to === id);
    return (depth[id] = ins.length ? 1 + Math.max(...ins.map((l) => depthOf(l.from, [...path, id]))) : 0);
  };
  // several wires between the same two blocks become a single one, with the names joined
  const wires = [], byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  for (const l of links) {
    const gate = l.input === GATE, key = `${l.from} ${l.to} ${gate ? l.output : ""}`;
    let w = wires.find((x) => x.key === key);
    if (!w) wires.push(w = { key, from: l.from, to: l.to, gate, no: gate && l.output === "falso", names: [] });  // it: output name
    const name = gmapPort(byId[l.from], l.output);
    if (!w.names.includes(name)) w.names.push(name);
  }
  const box = {};
  for (const n of nodes) {
    const text = gmapText(ex, n);
    const textW = Math.max(...text.lines.map((s) => text.field ? gmapWidth(s, 13, "--font-ui") : gmapWidth(s, 15, "--font-gauge", 600)));
    const slots = Math.max(wires.filter((w) => w.to === n.id && !w.gate).length, wires.filter((w) => w.from === n.id).length);
    box[n.id] = { n, ...text, col: depthOf(n.id),
                  w: Math.ceil(Math.max(GMAP.minW, gmapWidth(text.kind, 12.5, "--font-ui") + 24, textW + 24)),
                  h: Math.max(text.field ? 53 + 18 * (text.lines.length - 1) : 52, 20 + 14 * slots) };
  }
  for (const w of wires) {
    w.span = box[w.to].col - box[w.from].col;
    w.long = w.span > 1;
    w.lines = w.long ? [w.names.join(", ")] : gmapLines(w.names);
  }
  const cols = [];
  for (const n of nodes) (cols[box[n.id].col] ||= []).push(box[n.id]);
  for (let c = 0; c < cols.length; c++) cols[c] ||= [];
  const colW = cols.map((list) => Math.max(0, ...list.map((b) => b.w)));
  const gaps = cols.map((_, c) => Math.max(GMAP.gap, ...wires.filter((w) => !w.long && box[w.from].col === c)
    .map((w) => 32 + Math.max(...w.lines.map((s) => gmapWidth(s, 12.5, "--font-gauge", 600))))));
  const colX = [];
  let x = GMAP.pad;
  cols.forEach((_, c) => { colX[c] = x; x += colW[c] + gaps[c]; });
  const W = Math.ceil(colX[cols.length - 1] + colW[cols.length - 1] + GMAP.pad);
  // rows: every column stacked and centered; the order follows the position of the blocks it receives from (the true branch above the false one)
  const topLanes = wires.filter((w) => w.gate && w.long);
  const top = GMAP.top + topLanes.length * GMAP.lane;
  const stackH = (list) => list.reduce((s, b) => s + b.h, 0) + GMAP.vgap * Math.max(0, list.length - 1);
  const cy = top + Math.max(...cols.map(stackH)) / 2;
  cols.forEach((list, c) => {
    if (c > 0) {
      const at = (b) => {
        const src = wires.filter((w) => w.to === b.n.id).map((w) => box[w.from]);
        return src.length ? src.reduce((s, a) => s + a.y + a.h / 2, 0) / src.length : 0;
      };
      const rank = (b) => (wires.some((w) => w.to === b.n.id && w.no) ? 1 : 0);
      list.sort((a, b) => at(a) - at(b) || rank(a) - rank(b) || nodes.indexOf(a.n) - nodes.indexOf(b.n));
    }
    let y = cy - stackH(list) / 2;
    for (const b of list) {
      b.x = colX[c] + (colW[c] - b.w) / 2;
      b.y = y;
      y += b.h + GMAP.vgap;
    }
  });
  // long wires: they pass below the blocks (data) or above them (branches), each one in its own lane
  const bottom = Math.max(...Object.values(box).map((b) => b.y + b.h));
  const lanes = wires.filter((w) => !w.gate && w.long)
    .sort((a, b) => box[b.from].col - box[a.from].col || box[a.to].col - box[b.to].col || box[a.to].y - box[b.to].y);
  lanes.forEach((w, k) => { w.k = k; w.ly = bottom + 26 + k * GMAP.lane; });
  topLanes.sort((a, b) => box[b.from].col - box[a.from].col || box[a.to].col - box[b.to].col)
    .forEach((w, k) => { w.k = k; w.ly = top - 26 - k * GMAP.lane; });
  const H = Math.ceil(lanes.length ? lanes[lanes.length - 1].ly + 18 : bottom + GMAP.pad);
  // dots: one per wire, in order from the top so that the wires do not cross
  const centre = (b) => b.y + b.h / 2;
  const outKey = (w) => (w.long ? (w.gate ? -1e6 - w.k : 1e6 + w.k) : (w.gate ? box[w.to].y : centre(box[w.to])) + (w.no ? 0.5 : 0));
  const inKey = (w) => (w.long ? 1e6 + w.k : centre(box[w.from]));
  const slot = (b, i, n) => b.y + 12 + (b.h - 24) * (i + 0.5) / n;
  for (const b of Object.values(box)) {
    wires.filter((w) => w.from === b.n.id).sort((p, r) => outKey(p) - outKey(r)).forEach((w, i, all) => { w.y1 = slot(b, i, all.length); });
    wires.filter((w) => w.to === b.n.id && !w.gate).sort((p, r) => inKey(p) - inKey(r)).forEach((w, i, all) => { w.y2 = slot(b, i, all.length); });
  }
  return { box, wires, cols, colX, colW, W, H };
}
function gmapDescribe(ex, L) {
  const parts = [t("Diagram of the flow {flow}, from left to right", { flow: ex.flow.name })];
  const order = Object.values(L.box).sort((a, b) => a.col - b.col || a.y - b.y);
  const lower = (s) => s[0].toLowerCase() + s.slice(1), all = (list) => list.join(t(" and "));
  for (const b of order) {
    const [subject] = gmapNames(ex, b.n);
    const from = (w) => `${w.names.join(", ")} ${gmapNames(ex, L.box[w.from].n)[1]}`;
    const what = all(L.wires.filter((w) => w.to === b.n.id && !w.gate).map(from));
    if (b.n.type === "start") parts.push(t("{subject} has the fields {fields}", { subject, fields: ex.flow.inputs.join(", ") || t("none##fields") }));
    else if (b.n.type === "condition") parts.push(t("{subject} checks {what}", { subject, what: what || t("a value that is not connected") }));
    else {
      const s = what ? t("{subject} receives {what}", { subject, what }) : t("{subject} receives no values", { subject });
      const gates = L.wires.filter((w) => w.to === b.n.id && w.gate);
      const when = (g) => {
        const source = L.box[g.from].n, name = lower(gmapNames(ex, source)[0]);
        if (source.type !== "condition") return t("{name} takes the branch {branch}", { name, branch: g.names[0] });  // Switch
        return g.no ? t("{name} is false", { name }) : t("{name} is true", { name });
      };
      parts.push(gates.length ? t("{text}; it runs only when {when}", { text: s, when: all(gates.map(when)) }) : s);
    }
  }
  return parts.join(". ") + ".";
}
function renderFlowMap(ex) {
  const L = gmapLayout(ex), r = (v) => Math.round(v * 10) / 10;
  const svg = svgEl("svg", { viewBox: `0 0 ${L.W} ${L.H}`, width: L.W, height: L.H, role: "img", "aria-label": gmapDescribe(ex, L) });
  Object.assign(svg.style, { width: "100%", maxWidth: `${L.W}px`, minWidth: `${Math.round(L.W * GMAP.minScale)}px` });
  const wiresG = svgEl("g", {}), boxesG = svgEl("g", {}), portsG = svgEl("g", {}), labelsG = svgEl("g", {});
  const label = (lines, x, y, gate) => {
    lines.forEach((s, i) => {
      const text = svgEl("text", { x: r(x), y: r(y + 4.5 + (i - (lines.length - 1) / 2) * 15), class: gate ? "fm-label gate" : "fm-label", "text-anchor": "middle" });
      text.textContent = s;
      labelsG.append(text);
    });
  };
  const dot = (x, y, cls) => portsG.append(svgEl("circle", { cx: r(x), cy: r(y), r: cls === "fm-gate" ? 5 : 4.5, class: cls }));
  for (const w of L.wires) {
    const a = L.box[w.from], b = L.box[w.to], x1 = a.x + a.w, y1 = w.y1;
    let d, at;
    if (w.gate) {
      // branch: dashed, it arrives from above at the blue dot of the block (the activate input)
      const gx = b.x + 16, gy = b.y;
      if (w.long) {
        const nx = L.colX[a.col + 1];
        d = `M${r(x1)} ${r(y1)}C${r((x1 + nx) / 2)} ${r(y1)} ${r((x1 + nx) / 2)} ${r(w.ly)} ${r(nx)} ${r(w.ly)}` +
            `L${r(gx - 18)} ${r(w.ly)}Q${r(gx)} ${r(w.ly)} ${r(gx)} ${r(w.ly + 18)}L${r(gx)} ${r(gy)}`;
        at = [(nx + gx - 18) / 2, w.ly];
      } else {
        const p = [x1, y1, x1 + Math.max(24, (gx - x1) / 2), y1, gx - (gx - x1) * 0.3, gy - 36, gx, gy];
        d = `M${r(p[0])} ${r(p[1])}C${r(p[2])} ${r(p[3])} ${r(p[4])} ${r(p[5])} ${r(p[6])} ${r(p[7])}`;
        // true above the wire, false below it: they leave the condition close to each other and the labels do not touch
        at = [x1 + 7 + gmapWidth(w.lines[0], 12.5, "--font-gauge", 600) / 2, y1 + (w.no ? 10 : -10)];
      }
      dot(gx, gy, "fm-gate");
    } else {
      const x2 = b.x, y2 = w.y2;
      if (w.long) {
        const nx = L.colX[a.col + 1], px = L.colX[b.col - 1] + L.colW[b.col - 1];
        d = `M${r(x1)} ${r(y1)}C${r((x1 + nx) / 2)} ${r(y1)} ${r((x1 + nx) / 2)} ${r(w.ly)} ${r(nx)} ${r(w.ly)}` +
            `L${r(px)} ${r(w.ly)}C${r((px + x2) / 2)} ${r(w.ly)} ${r((px + x2) / 2)} ${r(y2)} ${r(x2)} ${r(y2)}`;
        at = [(nx + px) / 2, w.ly];
      } else {
        const dx = Math.max(20, (x2 - x1) / 2);
        d = `M${r(x1)} ${r(y1)}C${r(x1 + dx)} ${r(y1)} ${r(x2 - dx)} ${r(y2)} ${r(x2)} ${r(y2)}`;
        at = [(x1 + x2) / 2, (y1 + y2) / 2];
      }
      dot(x2, y2, "fm-port");
    }
    dot(x1, y1, "fm-port");
    wiresG.append(svgEl("path", { d, class: w.gate ? "fm-wire gate" : "fm-wire" }));
    label(w.lines, at[0], at[1], w.gate);
  }
  for (const b of Object.values(L.box)) {
    const g = svgEl("g", { class: `fm-node fm-${b.n.type}` });
    g.append(svgEl("rect", { x: r(b.x), y: r(b.y), width: b.w, height: b.h, rx: 8, class: "fm-box" }));
    if (b.field) {
      // the input has a colored header, as on the canvas
      g.append(svgEl("path", { class: "fm-head", d: `M${r(b.x + 0.5)} ${r(b.y + 26)}V${r(b.y + 8)}Q${r(b.x + 0.5)} ${r(b.y + 0.5)} ${r(b.x + 8)} ${r(b.y + 0.5)}` +
                                                    `H${r(b.x + b.w - 8)}Q${r(b.x + b.w - 0.5)} ${r(b.y + 0.5)} ${r(b.x + b.w - 0.5)} ${r(b.y + 8)}V${r(b.y + 26)}Z` }));
    }
    const kind = svgEl("text", { x: r(b.x + 12), y: r(b.y + 18), class: "fm-kind" });
    kind.textContent = b.kind;
    g.append(kind);
    b.lines.forEach((s, i) => {
      const text = svgEl("text", { x: r(b.x + 12), y: r(b.y + (b.field ? 43 : 39) + i * 18), class: b.field ? "fm-field" : "fm-name" });
      text.textContent = s;
      g.append(text);
    });
    boxesG.append(g);
  }
  svg.append(wiresG, boxesG, portsG, labelsG);
  const wrap = el("div", "flowmap");
  wrap.append(svg);
  return wrap;
}

function guideCsv(rows) {
  return "﻿" + rows.map((r) => r.map((c) => csvEscape(c, ";")).join(";")).join("\r\n") + "\r\n";
}
function renderGuide() {
  const box = $("guide-examples");
  if (box.children.length) return;
  for (const ex of GUIDE_EXAMPLES) {
    const card = el("section", "example");
    card.append(el("h3", "", ex.title), el("p", "", ex.what), el("p", "fine", ex.rule));
    card.append(renderFlowMap(ex));
    const sample = Object.entries(ex.sample || {});
    if (sample.length) card.append(el("p", "fine", t("Try it with: {values}", { values: sample.map(([k, v]) => `${k} = "${v}"`).join(", ") })));
    const actions = el("div", "run-actions");
    const create = el("button", "primary", t("Create this example"));
    create.type = "button";
    create.addEventListener("click", () => createGuideExample(ex, create));
    const csvButton = el("button", "", t("Download the test CSV"));
    csvButton.type = "button";
    csvButton.addEventListener("click", () => download(t("{name}_test.csv", { name: ex.flow.name }), guideCsv(ex.csv), "text/csv;charset=utf-8"));
    actions.append(create);
    if (ex.csv) actions.append(csvButton);
    card.append(actions);
    box.append(card);
  }
}
// the examples of the body flows that an example uses (body_flow of Loop and Video), at several levels too, before the example itself
function guideBodies(ex, seen = new Set([ex.flow.name])) {
  const out = [];
  for (const n of ex.flow.nodes) {
    const body = GUIDE_EXAMPLES.find((e) => n.body_flow && e.flow.name === n.body_flow);
    if (!body || seen.has(body.flow.name)) continue;
    seen.add(body.flow.name);
    out.push(...guideBodies(body, seen), body);
  }
  return out;
}
// the signature of a flow: the same blocks, values and wires give the same one, even with the defaults added by the PC
const GUIDA_PREDEFINITI = { http: { method: "GET", body_type: "json", timeout: 20 }, parse: { format: "auto" }, output: { format: "csv" },
                            llm: { max_tokens: 512, temperature: 0.7, reasoning: false } };
function guidaFirma(f) {
  const vuoto = (v) => v == null || v === "" || (typeof v === "object" && !Object.keys(v).length);
  const testo = (v) => Array.isArray(v) ? `[${v.map(testo)}]` : v && typeof v === "object"
    ? `{${Object.keys(v).filter((k) => !vuoto(v[k])).sort().map((k) => `${k}:${testo(v[k])}`)}}` : JSON.stringify(v ?? "");
  return testo([f.description || "", f.inputs || [], f.links,
                f.nodes.map((n) => ({ ...(GUIDA_PREDEFINITI[n.type] || TOOLS[n.type]?.create()), ...n }))]);
}
async function createGuideExample(ex, button) {
  if (!lasciaModifiche({ flusso: true })) return;
  button.disabled = true;
  try {
    let all = [...guideBodies(ex), ex];
    for (const e of all) for (const m of e.templates) if (!templates[m.name]) await e2eJson("POST", "/lmsnet/templates", m);
    await refreshTemplates();
    const { flows } = await e2eJson("GET", "/lmsnet/flows");
    const cambiato = (e) => { const f = flows.find((x) => x.name === e.flow.name); return f && guidaFirma(f) !== guidaFirma(e.flow); };
    const miei = all.filter(cambiato).map((e) => e.flow.name);
    if (miei.length && !confirm(t("{names}: already in this area and different from the example. Put it back as it is in the guide? OK: your changes are lost. Cancel: yours is opened.",
                                  { names: miei.join(t(" and ")) }))) all = all.filter((e) => !cambiato(e));
    for (const e of all) await e2eJson("POST", "/lmsnet/flows", e.flow);
    currentFlow = ex.flow.name;
    showView("flows");
    await refreshFlows();
    loadFlow(ex.flow.name);
    flowRunValues = { ...ex.sample };
    renderRunFields();
    setStatus(t("Example ready: press Run the flow, or upload the test CSV."));
  } catch (e) {
    setStatus(e.message, true);
  } finally {
    button.disabled = false;
  }
}

