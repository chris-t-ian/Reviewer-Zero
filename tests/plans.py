"""A plan without gaps, and a model client that answers from a list."""

from reviewer_zero.checks.plan.model import ClaimReview, Plan

GOOD = {
    "question": "Does a loss attack find members of the fine-tuning set of GPT-2 small?",
    "rationale": "We fine-tune the model on half of the texts and compare the loss on both halves.",
    "data": {"name": "WikiText-103", "what": "Paragraphs, assigned to both halves at random."},
    "groups": [
        {"name": "Loss attack", "role": "tested", "what": "Score is the loss of the model."},
        {
            "name": "Text-only classifier",
            "role": "baseline",
            "what": "Sees only the text. Rules out that the halves differ in their wording.",
        },
    ],
    "metric": {"name": "TPR at 1% FPR", "better": "higher"},
    "seeds": 5,
    "sample_size": {"n": 1000, "unit": "texts per group"},
    "expected_outcome": "We expect a higher TPR at 1% FPR than for the text-only classifier.",
    "falsified_if": "The mean TPR at 1% FPR over the 5 seeds is not at least one seed standard "
    "deviation above the text-only classifier.",
    "threats_to_validity": [
        "Only one small model is tested.",
        "Near-duplicate paragraphs can sit in both halves.",
        "The loss depends on the length of a paragraph.",
    ],
}
NO_CLAIMS = {"items": []}


def plan(**changes) -> Plan:
    return Plan.model_validate(GOOD | changes)


class FakeLLM:
    """Returns the next prepared answer for each schema and remembers the prompts."""

    def __init__(self, plans, reviews=()):
        self.answers = {Plan: list(plans), ClaimReview: list(reviews)}
        self.prompts = []

    def structured(self, role, schema, system, user, budget, max_tokens=4000):
        self.prompts.append(user)
        left = self.answers[schema]
        answer = left.pop(0) if left else NO_CLAIMS
        if isinstance(answer, Exception):
            raise answer
        return schema.model_validate(answer)

    def close(self):
        pass
