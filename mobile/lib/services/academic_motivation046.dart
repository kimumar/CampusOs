// Original Campus Walk study guidance and sourced public-domain excerpts.
const academicMotivation046 = <List<String>>[
  <String>["Purpose before comfort", "“I am rising to the work of a human being.” — Marcus Aurelius, Meditations V.1 (George Long)"],
  <String>["Recall before rereading", "Close your notes. Write what you remember, then compare it with the source. The gaps tell you what to study next."],
  <String>["The next proof", "A result you can reproduce without help is worth more than ten examples you merely recognize."],
  <String>["Make the difficult visible", "Name the exact step you cannot explain. A precise question is the beginning of a solution."],
  <String>["Practice under uncertainty", "Try a problem you have not seen before. Transfer of knowledge is a stronger test than repetition."],
  <String>["Compounding competence", "A useful study session produces something measurable: a solved problem, a clearer explanation or a corrected error."],
  <String>["Plan by outcomes", "Replace “study for two hours” with a concrete objective: solve five problems and explain the errors."],
  <String>["A better question", "Do not just ask whether an answer is right. Ask what assumptions make it right."],
  <String>["Earn understanding", "A formula is not a substitute for reasoning. Explain what changes when each variable changes."],
  <String>["Build a feedback loop", "Review one mistake from your last assessment. Change the method that produced it."],
  <String>["The discipline of study", "“Studies serve for delight, for ornament, and for ability.” — Francis Bacon, Of Studies (1625)"],
  <String>["Prepare for tomorrow", "Before leaving your desk, write down the first task for your next session."],
  <String>["Intellectual humility", "Admitting that an explanation is incomplete makes room for a better one."],
  <String>["Focus is a decision", "Choose one problem and remove the distractions that compete with it."],
  <String>["Use your lecturer", "Turn an unclear concept into a specific question you can ask at the next lecture."],
  <String>["Separate effort from results", "You cannot guarantee a grade, but you can improve the quality of your preparation."],
  <String>["Measure progress", "Compare today’s solution with your previous attempt. Identify one improvement, not just the score."],
  <String>["Strengthen the foundation", "When a difficult topic makes no sense, return to the prerequisite and rebuild the missing link."],
  <String>["Reason from first principles", "List what you know, what you assume and what you must prove. Then take the smallest valid step."],
  <String>["Space your learning", "Return to a topic after a gap and test your recall before opening the notes."],
  <String>["Think with evidence", "“I have steadily endeavoured to keep my mind free so as to give up any hypothesis ... as soon as facts are shown to be opposed to it.” — Charles Darwin, Autobiography"],
  <String>["Make knowledge useful", "Find a real example where today’s concept explains an outcome or helps solve a problem."],
  <String>["Review the evidence", "When two explanations disagree, identify what observation would distinguish them."],
  <String>["Practice explanation", "Teach one idea aloud in ordinary language. Technical terms should clarify, not conceal confusion."],
  <String>["Protect your capacity", "A rested mind is part of effective preparation. Plan difficult work when you can concentrate."],
  <String>["Make a start", "Begin with the smallest meaningful action: open the question, identify the givens and attempt one step."],
  <String>["Challenge your answer", "Check units, boundary conditions and alternative explanations before declaring a solution complete."],
  <String>["Choose a standard", "Aim for work you can defend with reasons, not merely work that fills a page."],
  <String>["Use feedback", "A correction is information about your current method, not a verdict on your future ability."],
  <String>["Build durable knowledge", "Connect one new idea to something you already understand. Explain the connection explicitly."],
  <String>["Direct your attention", "“Things not in our control are body, property, reputation, command” — Epictetus, Enchiridion 1 (Elizabeth Carter)"],
  <String>["Keep an error log", "Record the mistake, its cause and the corrected approach. Revisit it before the next assessment."],
  <String>["Work with precision", "When you use a technical term, define it clearly enough that another student could check your reasoning."],
  <String>["Test the assumption", "If your answer depends on an assumption, state it. Then ask what happens when it changes."],
  <String>["Design your study environment", "Put the materials you need within reach and remove one predictable interruption before you start."],
  <String>["Study actively", "Transform a paragraph into a question, answer it without looking, and check the result."],
  <String>["Think in systems", "Ask how the parts of a concept interact, rather than memorizing each part in isolation."],
  <String>["A useful comparison", "Solve the same type of problem in two ways. Explain why the methods agree or differ."],
  <String>["Improve the process", "If your preparation is not producing understanding, change the approach instead of adding empty hours."],
  <String>["A realistic plan", "Estimate the work required before committing to a deadline. Leave room for correction and revision."],
  <String>["Examine your assumptions", "“The unexamined life is not worth living.” — Socrates in Plato’s Apology, Jowett translation"],
  <String>["Understand the other argument", "“He who knows only his own side of the case, knows little of that.” — John Stuart Mill, On Liberty, Chapter II"],
  <String>["Read, discuss, write", "“Reading maketh a full man; conference a ready man; and writing an exact man.” — Francis Bacon, Of Studies"],
  <String>["Progress through effort", "“If there is no struggle, there is no progress.” — Frederick Douglass, West India Emancipation address (1857)"],
  <String>["Intellectual integrity", "“unless you have got truth, you have failed in your purpose to be educated.” — Booker T. Washington, Character Building"],
  <String>["Choose a deliberate path", "“Friend, bethink you first what it is you would do, and then what your own nature is able to bear.” — Epictetus, Golden Sayings"],
];

// Original study prompts, composed from specific topics and tested actions.
const _topics046 = <String>[
  "a lecture you found difficult",
  "an unfamiliar definition",
  "a past examination question",
  "your weakest course topic",
  "a formula you struggle to remember",
  "an assignment instruction",
  "a concept from last week",
  "the argument in a textbook chapter",
  "a difficult tutorial exercise",
  "a graph or diagram",
  "a laboratory result",
  "an example from your lecturer",
  "the conclusion of a research paper",
  "a foundational concept",
  "a proof or derivation",
  "a statistical result",
  "a case study",
  "a recurring mistake",
  "a problem with several possible solutions",
  "an important technical term",
  "a topic you have been avoiding",
  "a question from a classmate",
  "a theory that seems abstract",
  "a result you did not expect",
  "the topic of your next assessment",
  "the first chapter in a new module",
  "an explanation from your notes",
  "an unfamiliar method",
  "a completed homework problem",
  "the evidence behind a claim",
  "a difficult reading passage",
  "a concept in your degree programme",
  "a topic you previously memorised",
  "a skill relevant to your career",
  "a question that combines two topics",
  "a worked example",
  "a numerical calculation",
  "an idea you disagree with",
  "an old set of revision notes",
  "the hardest part of today’s work",
];
const _methods046 = <List<String>>[
  <String>["Recall", "Close your notes and write down what you can explain without help. Reopen them to identify one missing piece."],
  <String>["Clarify", "Write the exact question you need answered. A specific gap is easier to solve than a general feeling of confusion."],
  <String>["Explain", "Explain the idea to an imaginary beginner using ordinary language; define every technical term you use."],
  <String>["Verify", "Identify what evidence supports the explanation and what would make you change your mind."],
  <String>["Connect", "Find a connection to something you already understand. Write why that connection is valid."],
  <String>["Apply", "Create a small practical example, then check whether the principle predicts the outcome."],
  <String>["Compare", "Write two plausible explanations and identify the observation that would distinguish them."],
  <String>["Review", "Attempt the task before consulting a worked solution. Compare the reasoning, not just the final answer."],
  <String>["Plan", "Divide the work into three achievable steps and begin with the first one today."],
  <String>["Question", "List your assumptions. Identify one assumption you can test instead of taking it for granted."],
  <String>["Summarise", "Reduce the material to three key ideas and one unresolved question. Keep the summary accurate, not merely short."],
  <String>["Revisit", "Return to the topic after a gap and test what you remember before reading it again."],
  <String>["Improve", "Identify one measurable improvement you can make in your next attempt, then record the result."],
  <String>["Check", "Look for a counterexample, a missing condition or a limitation before accepting your conclusion."],
  <String>["Practice", "Try a new question rather than repeating the exact example. Use the result to guide your next session."],
  <String>["Organise", "Separate facts, definitions and conclusions in your notes. Make the relationships between them explicit."],
  <String>["Seek feedback", "Ask a classmate or lecturer to critique one specific part of your reasoning."],
  <String>["Start", "Give the task ten focused minutes with one clear objective. Decide the next step based on what you learn."],
  <String>["Measure", "Write down what you can now do that you could not do before. Use that evidence to choose your next goal."],
  <String>["Correct", "Find one error in your original attempt and explain why it happened. Then try the corrected approach."],
  <String>["Prioritise", "Identify the prerequisite that will make the biggest difference. Strengthen it before moving on."],
  <String>["Teach", "Prepare a one-minute explanation that includes an example and one limitation."],
  <String>["Transfer", "Choose a new setting in which the same idea might apply and explain what stays the same."],
  <String>["Reflect", "At the end of the session, name one insight, one difficulty and the first task for tomorrow."],
];

// Day-based rotation: the same calendar day retains the same underlying prompt
// when alarms are rescheduled. 960 combinations plus the authored library.
List<String> motivationForDay046(DateTime day, String context) {
  final index = DateTime.utc(day.year, day.month, day.day).difference(DateTime.utc(2020)).inDays;
  final quotes = academicMotivation046.where((m) => m[1].startsWith('“')).toList();
  final originals = academicMotivation046.where((m) => !m[1].startsWith('“')).toList();
  final total = originals.length + _topics046.length * _methods046.length;
  final slot = (index * 137) % total;
  List<String> message;
  if (index % 21 == 0 && quotes.isNotEmpty) {
    message = quotes[(index ~/ 21) % quotes.length];
  } else if (slot < originals.length) {
    message = originals[slot];
  } else {
    final k = slot - originals.length;
    final topic = _topics046[k % _topics046.length];
    final method = _methods046[k ~/ _topics046.length];
    message = <String>["${method[0]}: $topic", "Working on $topic? ${method[1]}"];
  }
  // The base prompt does not repeat just because a student's deadlines change.
  final lead = context == 'exam' ? 'Prepare deliberately. ' : context == 'assignment' ? 'Make the next deadline count. ' : '';
  return <String>[message[0], '$lead${message[1]}'];
}

// Source details survive Android's notification body truncation.
String? motivationSource046(String title) {
  for(final entry in academicMotivation046) {
    if(entry[0] == title && entry[1].startsWith('“')) return entry[1];
  }
  return null;
}
