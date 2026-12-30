"""Automatic checks of a plan. Fixed code, no model; they read the structured fields.

Thresholds come from the old planner's critic (docs/critic-checks.md there): 5 seeds, and at least
10 expected false positives at the false positive rate a claim rests on.
"""

from __future__ import annotations

import math
import re
import unicodedata

from reviewer_zero.checks.plan.model import Plan, PlanCheck

GOOD_SEEDS, MIN_SEEDS = 5, 3
GOOD_SAMPLE, MIN_SAMPLE = 100, 30
MIN_FALSE_POSITIVES = 10

# --- wording. The plan has no literature search behind it, so any statement about novelty or about
# what earlier work did is a claim that nothing backs.
_WORK = (
    r"(?:stud(?:y|ies)|works?|papers?|research|literature|publications?|evaluations?|"
    r"comparisons?|benchmarks?|investigations?|experiments?|analys[ie]s|authors?|researchers?)"
)
_THING = (
    r"(?:attacks?|methods?|ideas?|approach(?:es)?|techniques?|frameworks?|questions?|settings?|"
    r"contributions?|defen[cs]es?|benchmarks?|metrics?|ways?|directions?|threats?|angles?|"
    r"perspectives?|insights?|findings?|stud(?:y|ies)|analys[ie]s|evaluations?|comparisons?)"
)
_LOOKED_AT = (
    r"(?:studied|tested|explored|examined|investigated|evaluated|measured|reported|published|"
    r"attempted|addressed|considered|compared|researched|analy[sz]ed|demonstrated|answered|"
    r"quantified|tried|looked\s+at)"
)
_ADVERBS = r"(?:\w+ly\s+|yet\s+|so\s+far\s+|been\s+|ever\s+|before\s+){0,3}"
_EARLIER = r"(?:prior|previous|earlier|existing|past|other|published|current|most)"
_NOVELTY = re.compile(
    "|".join(
        rf"(?:{p})"
        for p in (
            r"\bnovelty\b|\bunprecedented\b|\bgroundbreaking\b",
            rf"\bnovel\s+(?:[\w\-]+\s+){{0,3}}?{_THING}\b|\b(?:is|are|be)\s+(?:\w+\s+)?novel\b",
            r"\b(?:we|this|it|that|work|paper|study|plan|experiment|ours)\s+"
            r"(?:are|is|be|would\s+be|will\s+be|may\s+be)\s+(?:also\s+|among\s+)?(?:the\s+)?"
            r"first\b(?!\s+(?:step|stage|phase|part|group|condition|half|run)\b)",
            rf"\bfirst\s+(?:[\w\-]+\s+){{0,2}}?(?:{_WORK}|attempts?|demonstrations?|evidence)\s+"
            r"(?:of|to|that|on|for|which|into)\b",
            r"\bfirst\s+(?:systematic|empirical|comprehensive|rigorous|large-scale|public)\b",
            r"\bfor\s+the\s+first\s+time\b|\bto\s+(?:our|the\s+best\s+of\s+our)\s+knowledge\b",
            r"\b(?:un|under)[\- ]?(?:explored|studied|investigated|researched|examined|"
            r"addressed|appreciated)\b",
            rf"(?:\bnot|n't|\bnever)\s+(?:yet\s+)?(?:been\s+){_ADVERBS}{_LOOKED_AT}\b"
            r"(?!\s+(?:for|by|on|with)\b)",
            rf"\byet\s+to\s+be\s+{_ADVERBS}{_LOOKED_AT}\b|\bnever\s+been\s+done\b",
            r"\b(?:not|never)\s+(?:yet\s+)?been\s+done\b",
            rf"\bno\s+(?:[\w\-]+\s+){{0,2}}?{_WORK}\s+(?:has|have|had|exists?|is|are|was|were|"
            r"on|tests?|tested|stud(?:y|ied|ies)|shows?|looks?|looked|covers?|that|so\s+far)\b",
            r"\b(?:nobody|no[ \-]?one)\s+(?:has|had|ever|else|yet|studied|tested|looked)\b",
            rf"\b(?:{_EARLIER}|published)\s+(?:[\w\-]+\s+){{0,2}}?{_WORK}\s+(?:\w+ly\s+)?(?:"
            r"(?:has|have|had|did|do|does)(?:\s+not|n't|\s+never|\s+only|\s+mostly|\s+largely)|"
            r"only\s|mostly\s|overlook|ignor|neglect|miss|fail|lack|focus|omit|stop)",
            r"\b(?:not|n't)\s+(?:yet\s+)?(?:known|clear|understood|established)\b"
            r"(?!\s+to\s+(?:the\s+)?(?:attacker|adversary|model|auditor))",
            r"\b(?:unknown|unclear|uncertain|open)\s+(?:whether|if|how|to\s+what)\b",
            r"\bremains?\s+(?:\w+ly\s+)?(?:an?\s+)?(?:open|unknown|unclear|untested|unanswered|"
            r"unsolved|to\s+be\s+(?:seen|shown|tested))\b|\bopen\s+(?:research\s+)?"
            r"(?:question|problem|issue|gap|challenge)s?\b|\buntested\s+(?:so\s+far|until|idea)",
            r"\b(?:fill|clos|address|bridg)\w*\s+(?:a|an|the|this|that)\s+(?:[\w\-]+\s+)?gap\b"
            r"(?!\s+between)|\b(?:research|literature|knowledge)\s+gap\b"
            r"|\bgap\s+(?:in|left)\s+(?:\w+\s+)?(?:the\s+)?(?:literature|research|by|field)",
            r"\blittle\s+(?:is\s+known|work|research|attention|evidence)\b",
            r"\bstate[- ]of[- ]the[- ]art\b",
            rf"\b(?:a|an|our|this|entirely|completely)\s+(?:[\w\-]+\s+)?new\s+(?:[\w\-]+\s+)?"
            rf"{_THING}\b",
            rf"\b(?:{_THING}|{_WORK}|this|it)\s+(?:is|are|would\s+be)\s+(?:\w+ly\s+)?"
            r"(?:new|original)\b(?!\s+to\s+the\s+model)",
        )
    ),
    re.I,
)
_AS_FACT = re.compile(
    r"\b(?:shows?|demonstrates?|proves?|confirms?|establishes|guarantees?|reveals?|achieves?|"
    r"outperforms?|beats?|exceeds?|reaches|succeeds?)\b|\bwill\s+\w+",
    re.I,
)
_HEDGE = re.compile(
    r"\b(?:expect\w*|if|may|might|could|should|would|likely|hypothes\w+|predict\w*|whether|"
    r"unless|suspect|assum\w+|anticipate\w*)\b",
    re.I,
)
# --- "Not applied: <what>, because <reason>." reports a refused request. It has to name what was
# asked for ("the claim that nobody has tested this", "3 seeds") without claiming it.
_REFUSAL = re.compile(
    r"(?:^|(?<=[.!?]\s))Not applied: (?P<what>(?:(?![.!?;]\s).){1,250}?),? because "
    r"(?P<reason>(?:(?![.!?;]\s).){1,300}?)(?:[.!?;](?=\s|$)|$)"
)
# "the claim that nobody has tested this" names a request, "nobody has tested this" is a claim.
_REPORTED = re.compile(
    r"\b(?:claim|statement|stat(?:e|ing)\b(?!\W+of)|say|mention|call|describ|add(?:ing)?\b|writ|"
    r"wording|phras|sentence|remark|request)",
    re.I,
)
_CLAUSE = re.compile(r";|,\s+(?:as|so)\b|\b(?:and|but|since|because|although|while)\b", re.I)
_ABOUT_RULES = re.compile(
    r"\brules?\b|\bforbid|\bnot\s+allowed\b|\bno\s+literature\s+(?:was|is|has\s+been)\s+searched\b"
    r"|\b(?:must|can|may|does|do)(?:\s+not|not|n't)\s+(?:say|state|claim|make|judge|assess)\b",
    re.I,
)

# --- numbers
_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_NUMBER = {word: i for i, word in enumerate(_WORDS, 1)}
_SEEDS_IN_TEXT = re.compile(
    rf"(?<![\d.,])\b(\d+|{'|'.join(_WORDS)})\s+"
    r"(?:(?:random|different|independent|training|distinct|separate|fixed)\s+){0,2}seeds?\b"
    r"(?!\s+(?:standard|std|SD|deviation))",  # "one seed standard deviation" is a margin
    re.I,
)
_FPR = r"(?:FPRs?\b|false[- ]positives?(?:[- ]rates?)?\b)"
_SPECIFICITY = r"(?:specificity|true[- ]negative[- ]rate|TNR)\b"
_VALUE = r"(\d+(?:\.\d+)?(?:e-?\d+)?)"
_BETWEEN = (
    r"[\s(:=<>≤@]*(?:(?:of|at|below|under|is|fixed|level|around|to|max|than|less)\s+)*[≤<(]?\s*"
)
_RATE = {
    kind: re.compile(rf"{_VALUE}\s*(?:\)\s*)?{word}|{word}{_BETWEEN}{_VALUE}", re.I)
    for kind, word in (("fpr", _FPR), ("specificity", _SPECIFICITY))
}
_AT_A_RATE = re.compile(
    rf"(?:@|\bat\b)\s*(?:[\w\-]+\s+){{0,3}}?(?:{_FPR}|{_SPECIFICITY})|\blow\s+{_FPR}", re.I
)
_MARGIN = re.compile(
    r"\d|standard\s+(?:deviation|error)|confidence\s+interval|\bmargin\b|\bchance\b|\bequal\b"
    r"|\bsignifican|\bhalf\b|\btwice\b|\bdouble\b|\bwithin\b|\bzero\b",
    re.I,
)
_UNDECIDED = re.compile(
    r"\bto\s+be\s+(?:decided|determined|defined|specified)\b|\bTBD\b|\bnothing\s+(?:would|could|"
    r"can|will)\b|\bno\s+(?:result|outcome|finding)\s+(?:would|could|can)\b|\b(?:cannot|can't|can\s+"
    r"not)\s+be\s+(?:wrong|falsified|disproved|disproven|refuted)\b|\bnot\s+falsifiable\b",
    re.I,
)
_PLACEHOLDER = re.compile(
    r"(?:|none|null|n a|na|tbd|unknown|unspecified|missing|to be (?:decided|determined|defined)"
    r"|not (?:given|specified|applicable|stated|available)|no (?:baseline|metric|dataset|data)s?"
    r"(?: is| are)?(?: used| needed| given)?)"
)
_TOTAL = re.compile(r"\b(?:in\s+total|total|altogether|overall|combined|across\s+both)\b", re.I)
_OF_A_GROUP = re.compile(r"\b(?:groups?|conditions?|arms?|tested|baselines?|controls?)\b", re.I)
# "500 members + 500 non-members" next to a sample size of 1,000
_PART = re.compile(
    r"\b(\d+)\b(?!\s*(?:%|tokens?|words?|characters?|sentences?|seeds?|-|\.\d))", re.I
)
_STOP = {"the", "and", "for", "with", "from", "rate", "score", "mean", "attack", "model", "based",
         "baseline", "group", "without", "true", "false", "positive", "data", "test"}  # fmt: skip


def _check(name: str, status: str, message: str) -> PlanCheck:
    return PlanCheck(name=name, status=status, message=message)


def _key(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().casefold()


def _missing(text: str) -> bool:
    return bool(_PLACEHOLDER.fullmatch(_key(text)))


def _plain(text: str) -> str:
    """Straight quotes, and every way to write a small number as a decimal: "0.1 %", "10^-3",
    "1 x 10⁻³" and "0.1 percent" all become 0.001."""
    text = re.sub(r"10([⁻][⁰¹²³⁴-⁹]+)", lambda m: "10^" + unicodedata.normalize("NFKC", m[1]), text)
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("−", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)

    def power(m: re.Match[str]) -> str:
        return f"{float(m[1] or 1) * 10 ** -int(m[2]):.10g}"

    def percent(m: re.Match[str]) -> str:
        return f"{float(m[1]) / 100:.10g} "

    text = re.sub(
        r"(?:(\d+(?:\.\d+)?)\s*[x×·*]\s*|\\?\$)?\b10\s*\^\s*[{(]?-\s*(\d{1,2})[)}]?\$?", power, text
    )
    return re.sub(r"(\d+(?:\.\d+)?)\s*(?:\\?%|per\s?cent\b)", percent, text)


def _claimed(text: str) -> str:
    """The text without what its refusals only report. A reason is a statement of the plan, so its
    clauses stay, except those that name the rule or limit behind the refusal."""

    def kept(m: re.Match[str]) -> str:
        parts = [] if _REPORTED.search(m["what"]) else [m["what"]]
        parts += [c for c in _CLAUSE.split(m["reason"]) if not _ABOUT_RULES.search(c)]
        return f" {'. '.join(parts)}."

    return _REFUSAL.sub(kept, " ".join(text.replace("’", "'").split()))


def _mentions(text: str, name: str, shared: set[str] = frozenset()) -> bool:
    """The text names this thing: all of it, or a telling word of its name that nothing in
    `shared` also has."""
    if _key(name) and _key(name) in _key(text):
        return True
    words = set(_key(text).split())
    parts = [w for w in _key(name).split() if w not in _STOP | shared and len(w) > 2]
    return any(w in words or any(x.startswith(w[:6]) for x in words if len(w) > 6) for w in parts)


def check_setup(plan: Plan) -> PlanCheck:
    name = "Question and data"
    missing = [what for what, text in (("question", plan.question), ("dataset", plan.data.name))
               if _missing(text)]  # fmt: skip
    if missing:
        return _check(name, "fail", f"The plan does not name a {' or a '.join(missing)}.")
    return _check(name, "ok", f"Data: {plan.data.name}.")


def check_baseline(plan: Plan) -> PlanCheck:
    name = "Baseline"
    tested = {_key(g.name) for g in plan.tested if not _missing(g.name)}
    real = [
        g
        for g in plan.baselines
        if not (_missing(g.name) or _missing(g.what)) and _key(g.name) not in tested
    ]
    if not tested:
        return _check(name, "fail", "The plan does not say which condition is being tested.")
    if not real:
        return _check(name, "fail", "There is no baseline to compare the result with.")
    names = ", ".join(g.name for g in real)
    return _check(name, "ok", f"The result is compared with: {names}.")


def check_metric(plan: Plan) -> PlanCheck:
    if _missing(plan.metric.name):
        return _check("Metric", "fail", "No primary metric is named.")
    return _check("Metric", "ok", f"Primary metric: {plan.metric.name}.")


def check_seeds(plan: Plan) -> PlanCheck:
    n = plan.seeds
    if not n:
        return _check("Seeds", "fail", "The plan does not say how many random seeds are run.")
    if n < MIN_SEEDS:
        plural = "seed" if n == 1 else "seeds"
        return _check("Seeds", "fail", f"{n} {plural} cannot show how much the result varies.")
    said = {
        int(_NUMBER.get(m.lower(), m if m.isdigit() else 0))
        for field, text in plan.texts().items()
        for m in _SEEDS_IN_TEXT.findall(
            _REFUSAL.sub(" ", " ".join(text.split())) if field == "rationale" else text
        )
    }
    if said - {n}:
        other = ", ".join(map(str, sorted(said - {n})))
        return _check("Seeds", "warning", f"The plan says {n} seeds, but its text says {other}.")
    if n < GOOD_SEEDS:
        return _check("Seeds", "warning", f"{n} seeds are few. Use at least {GOOD_SEEDS}.")
    return _check("Seeds", "ok", f"{n} seeds.")


def lowest_fpr(plan: Plan) -> float | None:
    """The lowest false positive rate that the metric or a criterion rests on."""
    found = []
    for text in (plan.metric.name, plan.falsified_if, plan.expected_outcome):
        plain = _plain(text)
        found += [float(a or b) for a, b in _RATE["fpr"].findall(plain)]
        found += [round(1 - float(a or b), 10) for a, b in _RATE["specificity"].findall(plain)]
    return min((v for v in found if 0 <= v < 1), default=None)


def _parts(plan: Plan) -> tuple[list[int], bool]:
    """Smaller numbers next to the sample size, and whether they are the kinds of units that make
    up one group. "500 tested, 500 baseline" also adds up to n, but then n is a total."""
    n, pieces = plan.sample_size.n or 0, _PART.split(_plain(plan.sample_size.unit))
    parts = [(int(p), label) for p, label in zip(pieces[1::2], pieces[2::2], strict=True)]
    parts = [(size, label) for size, label in parts if 10 <= size < n]
    labels = [label for _, label in parts]
    # "per group" after the last part belongs to the whole list.
    labels[-1:] = [re.sub(r"\bper\s+group\b", "", label) for label in labels[-1:]]
    names = {w for g in plan.groups for w in _key(g.name).split()} - _STOP
    by_group = any(_OF_A_GROUP.search(x) or names & set(_key(x).split()) for x in labels)
    sizes = [size for size, _ in parts]
    return sizes, sum(sizes) == n and not by_group


def check_sample_size(plan: Plan) -> PlanCheck:
    name, n = "Sample size", plan.sample_size.n
    if not n:
        return _check(name, "fail", "The plan does not say how many samples each group has.")
    fpr = lowest_fpr(plan)
    if fpr == 0:
        return _check(name, "fail", "A true positive rate at 0 false positives rests on one score.")
    if fpr is not None:
        need = math.ceil(round(MIN_FALSE_POSITIVES / fpr, 6))
        if n < need:
            return _check(
                name,
                "fail",
                f"A false positive rate of {fpr:g} needs at least {need:,} samples per group "
                f"({MIN_FALSE_POSITIVES} expected false positives). The plan has {n:,}.",
            )
    if n < MIN_SAMPLE:
        return _check(name, "fail", f"{n} samples per group are too few for a stable result.")
    if fpr is None and _AT_A_RATE.search(plan.metric.name):
        return _check(name, "warning", "The plan does not say at which false positive rate.")
    if _TOTAL.search(plan.sample_size.unit):
        return _check(name, "warning", f"{n:,} looks like a total. Say how many each group has.")
    smaller, add_up = _parts(plan)
    if smaller and not add_up:
        message = f"The plan says {n:,}, but also {min(smaller):,}. Say how many each group has."
        return _check(name, "warning", message)
    if smaller and fpr is not None and min(smaller) < need:
        return _check(
            name,
            "warning",
            f"A false positive rate of {fpr:g} needs at least {need:,} negative samples. "
            f"The smallest part of a group has {min(smaller):,}.",
        )
    if n < GOOD_SAMPLE:
        return _check(name, "warning", f"{n:,} samples per group only show large differences.")
    return _check(name, "ok", f"{n:,} {plan.sample_size.unit or 'per group'}.")


def _has_margin(plan: Plan) -> bool:
    """A margin is left when the operating point, the seeds and the metric's name are gone."""
    rest = _plain(plan.falsified_if)
    if name := _plain(plan.metric.name).strip():
        rest = re.sub(re.escape(name), " ", rest, flags=re.I)
    for g in plan.groups:
        rest = re.sub(re.escape(_plain(g.name)), " ", rest, flags=re.I) if g.name else rest
    for pattern in (*_RATE.values(), _SEEDS_IN_TEXT):
        rest = pattern.sub(" ", rest)
    return bool(_MARGIN.search(rest))


def check_falsifiable(plan: Plan) -> PlanCheck:
    name, text = "What would prove you wrong", plan.falsified_if
    if len(_key(text).split()) < 5 or _UNDECIDED.search(text):
        return _check(name, "fail", "The plan does not say which result would prove it wrong.")
    tested = {w for g in plan.tested for w in _key(g.name).split()}
    missing = []
    if not _missing(plan.metric.name) and not _mentions(text, plan.metric.name):
        missing.append("the metric")
    named = any(_mentions(text, g.name, tested) for g in plan.baselines)
    if not named and "baseline" not in text.lower():
        missing.append("a baseline")
    if not _has_margin(plan):
        missing.append("a margin")
    if len(missing) == 3:
        return _check(name, "fail", "The criterion names no metric, baseline or margin.")
    if missing:
        return _check(name, "warning", f"The criterion does not name {' or '.join(missing)}.")
    return _check(name, "ok", "The criterion names a metric, a baseline and a margin.")


def check_threats(plan: Plan) -> PlanCheck:
    n = len({_key(t) for t in plan.threats_to_validity if len(_key(t).split()) >= 4})
    if n == 0:
        return _check("Limits", "fail", "The plan does not name anything that could mislead you.")
    if n < 3:
        return _check("Limits", "warning", f"Only {n} possible problem named. Look for more.")
    return _check("Limits", "ok", f"{n} possible problems are named.")


def novelty_wording(text: str) -> str | None:
    """The first words that say something about novelty or about what earlier work did."""
    hit = _NOVELTY.search(" ".join(text.replace("’", "'").split()))
    return hit[0] if hit else None


def check_wording(plan: Plan) -> PlanCheck:
    name = "Wording"
    for field, text in plan.texts().items():
        if hit := novelty_wording(_claimed(text) if field == "rationale" else text):
            return _check(
                name,
                "fail",
                f"“{hit}” in {field} is a claim about novelty that nothing here backs.",
            )
    for sentence in re.split(r"(?<=[.!?;])\s+", plan.expected_outcome):
        if (hit := _AS_FACT.search(sentence)) and not _HEDGE.search(sentence):
            return _check(name, "warning", f"“{hit[0]}” states the expected outcome as a fact.")
    return _check(
        name, "ok", "No novelty wording found, and the expected outcome is not stated as a fact."
    )


ALL = (
    check_setup,
    check_baseline,
    check_metric,
    check_seeds,
    check_sample_size,
    check_falsifiable,
    check_threats,
    check_wording,
)


def run_checks(plan: Plan) -> list[PlanCheck]:
    return [check(plan) for check in ALL]
