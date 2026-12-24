// Original educational explanations and attributed public-domain quotations.
// Evergreen context is never presented as a breaking news report.
const dailyInsightHours056 = <int>[9, 12, 15, 18, 21];
// Twenty-day rotation: morning logic and afternoon philosophy/reasoning;
// other slots distribute the remaining domains without dropping any item.
const dailyInsights056 = <List<String>>[
  <String>["Logic · Validity", "A valid argument guarantees its conclusion only if its premises are true. Validity and truth are different properties."],
  <String>["Science · Climate", "Weather describes short-term conditions; climate describes patterns over longer periods. A cold day alone cannot establish a climate trend."],
  <String>["Philosophy · Socrates", "“The unexamined life is not worth living.” — Plato, Apology 38a, Jowett translation."],
  <String>["World knowledge · Inflation", "Lower inflation means prices are rising more slowly, not necessarily falling. Falling overall prices are called deflation."],
  <String>["Economics · Real income", "Real income accounts for changes in purchasing power, unlike nominal income measured simply in currency units."],
  <String>["Logic · Base rates", "A rare condition can produce many false positives even with a good test. Consider how common it is before interpreting a result."],
  <String>["Psychology · Working memory", "Working memory holds and manipulates a limited amount of information temporarily, such as numbers used in mental arithmetic."],
  <String>["Philosophy · Mill", "“He who knows only his own side of the case, knows little of that.” — J. S. Mill, On Liberty, chapter II."],
  <String>["Science · Energy", "Power measures the rate of energy use; energy measures the amount used. A 1 kW device running for one hour uses 1 kWh."],
  <String>["Technology · Encryption", "Encryption transforms readable data using a key so that unauthorized readers cannot easily recover its contents."],
  <String>["Logic · Correlation", "Two things changing together does not establish causation. A third factor or reverse causation may explain the relationship."],
  <String>["Mathematics · Prime numbers", "A prime number is a whole number greater than one with exactly two positive divisors: one and itself."],
  <String>["Philosophy · Ethics", "Utilitarianism evaluates actions by their consequences for overall well-being. Other ethical theories place more weight on duties or rights."],
  <String>["History · Primary sources", "A primary source comes from the period or event being studied. It still requires assessment of context, reliability and bias."],
  <String>["Science · Antibiotics", "Antibiotics treat susceptible bacterial infections, not viruses. Resistance can evolve when bacteria survive exposure and reproduce."],
  <String>["Logic · False dilemma", "A false dilemma presents only two choices when more exist. Before choosing a side, ask which alternatives were excluded."],
  <String>["World knowledge · Exchange rates", "When a currency weakens, imports priced in another currency generally cost more in local currency, all else equal."],
  <String>["Philosophy · Epistemology", "Epistemology studies knowledge: what counts as knowledge, how beliefs are justified and what distinguishes knowing from guessing."],
  <String>["Science · Satellites", "A satellite stays in orbit because gravity continuously bends its path as it moves forward; it is not outside gravity."],
  <String>["Entrepreneurship · Break-even", "Break-even occurs when total revenue equals total costs. A positive sales volume alone does not establish profitability."],
  <String>["Logic · Counterexample", "One genuine counterexample is enough to disprove a universal claim. Many supporting examples cannot by themselves prove it."],
  <String>["Economics · Marginal cost", "Marginal cost is the extra cost of producing one additional unit, rather than the average cost of all units."],
  <String>["Philosophy · Stoicism", "Stoic ethics distinguishes what depends on our judgments and choices from external outcomes we cannot fully control."],
  <String>["World knowledge · GDP", "GDP measures production within an economy, not happiness, equality or every aspect of human welfare."],
  <String>["Science · Artificial intelligence", "A language model predicts patterns in text. Fluency is not proof of truth, so independently check consequential claims."],
  <String>["Logic · Straw man", "A straw-man argument attacks a distorted version of another position rather than the position itself."],
  <String>["Psychology · Retrieval practice", "Trying to recall information can strengthen later recall more effectively than merely rereading it."],
  <String>["Philosophy · Justice", "Distributive justice asks how benefits and burdens should be shared. Equality, need and contribution are different possible principles."],
  <String>["Technology · Hashing", "A cryptographic hash maps input to a fixed-length digest. Unlike encryption, hashing is not designed to be reversed."],
  <String>["Science · Renewable energy", "Solar panels generate direct current; an inverter converts it to alternating current for many household and grid applications."],
  <String>["Logic · Necessary vs sufficient", "A necessary condition must hold for a result; a sufficient condition guarantees it. Being necessary does not make a condition sufficient."],
  <String>["Mathematics · Probability", "Probabilities range from zero to one. Independent events do not change each other's probabilities."],
  <String>["Philosophy · Virtue ethics", "Virtue ethics emphasizes character and practical wisdom, asking what a good person would do rather than only applying rules."],
  <String>["World knowledge · Interest rates", "Higher policy rates can reduce borrowing and spending, but the effects depend on how financial markets and households respond."],
  <String>["Science · Water", "Water vapor is an important greenhouse gas. Its atmospheric concentration is influenced strongly by temperature."],
  <String>["Logic · Burden of proof", "A claim does not become true merely because nobody has disproved it. Evidence is needed to establish it."],
  <String>["Economics · Externalities", "An externality is a cost or benefit affecting others that is not fully reflected in the transaction's price."],
  <String>["Philosophy · Fallibilism", "Fallibilism holds that our beliefs can be mistaken even when well justified. Revising a belief in light of evidence is rational."],
  <String>["History · Chronology", "Chronology establishes the order of events. Earlier events may influence later events, but sequence alone does not prove causation."],
  <String>["Science · Genetics", "Genes are segments of DNA that contribute to biological functions. Most complex traits involve multiple genes and environmental factors."],
  <String>["Logic · Selection bias", "A sample can mislead if the way it was selected systematically excludes parts of the population."],
  <String>["World knowledge · Trade", "A trade deficit means imports exceed exports over a period. It does not, by itself, prove that an economy is losing money."],
  <String>["Philosophy · Bacon", "“Studies serve for delight, for ornament, and for ability.” — Francis Bacon, Of Studies (1625)."],
  <String>["Psychology · Spacing", "Learning spread across multiple sessions often improves long-term retention compared with a single concentrated session."],
  <String>["Science · Pressure", "Pressure is force divided by area. The same force produces greater pressure when applied over a smaller area."],
  <String>["Logic · Denominator", "A change from 2 to 4 is a 100% increase; from 200 to 202 is 1%. Absolute and relative changes tell different stories."],
  <String>["Logic · Opportunity cost", "The cost of choosing an option includes the value of the best alternative you give up."],
  <String>["Philosophy · Deontology", "Deontological ethics evaluates actions partly by duties and principles, not solely by the outcomes they produce."],
  <String>["Technology · Internet", "The internet connects networks; the World Wide Web is a system of linked resources that operates on top of the internet."],
  <String>["Science · Heat transfer", "Conduction transfers energy through interactions in matter, convection through fluid motion, and radiation through electromagnetic waves."],
  <String>["Logic · Ad hominem", "Criticizing a speaker’s character does not establish that their argument is false. Evaluate the evidence and reasoning."],
  <String>["World knowledge · Demographics", "A population can keep growing even as fertility falls, because a large younger generation is entering its childbearing years."],
  <String>["Philosophy · Skepticism", "Philosophical skepticism examines the limits of knowledge and the grounds on which we claim certainty."],
  <String>["Economics · Productivity", "Productivity measures output relative to inputs. Working longer hours does not necessarily increase output per hour."],
  <String>["Mathematics · Mean and median", "A mean uses every value in a data set; a median identifies its central ordered position. They can differ greatly in skewed data."],
  <String>["Logic · Confirmation bias", "People tend to favor information supporting existing beliefs. Deliberately consider credible evidence that could contradict your conclusion."],
  <String>["Science · Conservation", "In an isolated system, total energy is conserved even when it changes form."],
  <String>["Philosophy · Aesthetics", "Aesthetics asks what beauty, art and aesthetic experience mean, and how we justify judgments about them."],
  <String>["Psychology · Framing", "People can make different choices when the same outcomes are described as gains rather than losses."],
  <String>["World knowledge · Debt", "A deficit is a shortfall over a period. Debt is an outstanding stock of borrowing; the two are related but not identical."],
  <String>["Logic · Modus ponens", "If P implies Q, and P is true, then Q follows. The rule is valid regardless of the subject matter."],
  <String>["Science · Earth's seasons", "Seasons arise primarily from Earth's axial tilt, which changes sunlight angle and day length throughout the year."],
  <String>["Philosophy · Personal identity", "Personal identity debates ask what makes a person the same person over time: memory, continuity, the body or something else."],
  <String>["History · Archaeology", "Archaeology studies human societies through material remains, which can reveal aspects of life absent from written records."],
  <String>["Economics · Diversification", "Diversification spreads exposure across different assets or activities. It can reduce some risks but cannot eliminate all risk."],
  <String>["Logic · Denying the antecedent", "If rain makes a road wet, no rain does not imply a dry road. Other causes of wetness may exist."],
  <String>["Science · Sound", "Sound is a mechanical wave and needs a medium. It cannot travel through a perfect vacuum."],
  <String>["Philosophy · Philosophy of science", "Scientific theories can be judged by explanatory power, evidence and predictive success; philosophical questions examine those standards."],
  <String>["World knowledge · Public goods", "A pure public good is non-excludable and non-rival: one person benefiting does not reduce another’s benefit. A lighthouse is a classic example."],
  <String>["Technology · Databases", "An index can speed up database reads, but usually requires extra storage and maintenance when records change."],
  <String>["Logic · Affirming the consequent", "A wet road does not prove it rained. A conclusion can have more than one possible explanation."],
  <String>["Science · Acids and bases", "The pH scale is logarithmic: a one-unit decrease represents roughly ten times greater hydrogen ion activity."],
  <String>["Philosophy · Moral luck", "Moral luck concerns situations in which judgments about a person's actions depend on outcomes beyond that person's control."],
  <String>["Mathematics · Exponential growth", "Exponential growth multiplies a quantity by a constant factor per equal interval, rather than adding a fixed amount."],
  <String>["Psychology · Anchoring", "An initial number or reference point can influence later estimates, even when it is not especially relevant."],
  <String>["Logic · Induction", "Inductive reasoning uses observations to support a general conclusion. Even strong evidence does not guarantee the next observation."],
  <String>["Science · Photosynthesis", "Plants use light energy to build organic molecules from carbon dioxide and water, releasing oxygen in oxygenic photosynthesis."],
  <String>["Philosophy · Social contract", "Social contract theories explore how political authority and social obligations might be justified through agreement."],
  <String>["World knowledge · Migration", "Net migration is immigration minus emigration during a period. It is only one component of population change."],
  <String>["Entrepreneurship · Cash flow", "A profitable business can still face cash shortages if customer payments arrive after its expenses must be paid."],
  <String>["Logic · Deduction", "Deductive reasoning aims for conclusions that must follow from the premises, rather than conclusions that are merely probable."],
  <String>["Economics · Comparative advantage", "A party has comparative advantage when it can produce something at a lower opportunity cost than another party."],
  <String>["Philosophy · Pragmatism", "Pragmatism emphasizes the practical consequences of ideas and the role of inquiry in developing knowledge."],
  <String>["Science · Evolution", "Natural selection changes the frequency of inherited traits across generations; individuals do not evolve genetically during their lives."],
  <String>["History · Oral history", "Oral history preserves people's recollections and experiences; historians assess these accounts alongside other evidence."],
  <String>["Logic · Equivocation", "An argument can mislead by switching the meaning of a word midway. Check that key terms keep their meaning."],
  <String>["World knowledge · Supply chains", "A disruption in one input can reduce production far downstream, even if all the other inputs remain available."],
  <String>["Philosophy · Autonomy", "Autonomy concerns self-governance: acting according to reasons and commitments one can meaningfully endorse."],
  <String>["Science · Density", "Density is mass per unit volume. Objects float in a fluid when their average density is lower than that of the fluid."],
  <String>["Technology · GPS", "Satellite navigation uses signals and timing to estimate position; accurate timing is essential to the distance calculation."],
  <String>["Logic · Scope", "A statement about some members of a group is not a statement about every member. Quantifiers change the claim."],
  <String>["Mathematics · Units", "Dimensional analysis checks whether units on both sides of an equation are compatible. It can reveal calculation errors."],
  <String>["Philosophy · Thought experiments", "A thought experiment uses an imagined situation to test principles or reveal assumptions without conducting a physical experiment."],
  <String>["Science · Vaccination", "Vaccines prepare immune responses to particular pathogens or components without requiring the full disease experience."],
  <String>["Psychology · Metacognition", "Metacognition means monitoring your own thinking and learning, including recognizing when you do not understand something."],
  <String>["Logic · Regression to the mean", "An extreme measurement is often followed by a less extreme one, even without an intervention."],
  <String>["Economics · Compound growth", "With compound growth, each period's change applies to the accumulated total, not only the starting amount."],
  <String>["Logic · Survivorship bias", "Studying successful examples alone can hide the many failed examples that followed similar strategies."],
  <String>["World knowledge · Statistics", "A median divides ordered observations into two halves. Unlike a mean, it is less affected by extreme values."],
  <String>["Science · Light", "Visible light is a small part of the electromagnetic spectrum, which also includes radio waves, infrared and ultraviolet."],
];

List<String> insightForSlot056(DateTime day, int hour) {
  final slot = dailyInsightHours056.indexOf(hour);
  if (slot < 0) throw ArgumentError.value(hour, 'hour');
  final days = DateTime.utc(day.year, day.month, day.day).difference(DateTime.utc(2026, 1, 1)).inDays;
  return dailyInsights056[(days * dailyInsightHours056.length + slot) % dailyInsights056.length];
}

// Reviewed current-affairs briefs are usable only on the stated local day
// and before their explicit expiry; malformed data falls back to evergreen facts.
List<String>? currentAffairs056(Map<String, dynamic> raw, DateTime at) {
  final title = raw['title'], body = raw['body'], publisher = raw['publisher'];
  final url = Uri.tryParse((raw['source_url'] ?? '').toString());
  if (url == null || url.scheme != 'https' || url.host.isEmpty || url.userInfo.isNotEmpty || url.port != 443) return null;
  final expiry = DateTime.tryParse((raw['expires_at'] ?? '').toString());
  final published = DateTime.tryParse((raw['published_at'] ?? '').toString());
  final now = DateTime.now();
  if (title is! String || body is! String || publisher is! String ||
      title.trim().isEmpty || body.trim().isEmpty || publisher.trim().isEmpty ||
      expiry == null || published == null || published.isAfter(now) ||
      !expiry.isAfter(at) || at.isBefore(now) ||
      published.isBefore(now.subtract(const Duration(hours: 48)))) {
    return null;
  }
  final date = published.toLocal();
  if (date.year != at.year || date.month != at.month || date.day != at.day) return null;
  final text = '$body — $publisher';
  if (title.length > 64 || text.length > 180) return null;
  return [raw['kind'] == 'publisher_report' ? 'World update · Publisher report' : 'World update · $title', text];
}
