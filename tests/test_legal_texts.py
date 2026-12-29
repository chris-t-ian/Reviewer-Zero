"""The privacy notice and the terms on the page say exactly what docs/legal-texts.md says."""

import re

import pytest
from reviewer_zero.core.config import ROOT, get_config

DATE = r"\d{1,2} [A-Z][a-z]+ 20\d\d"
PAGE = (ROOT / "frontend/src/pages/InfoPages.tsx").read_text("utf-8")
TEXTS = (ROOT / "docs/legal-texts.md").read_text("utf-8")


def flat(text: str) -> str:
    return " ".join(text.split())


def wanted(title: str) -> str:
    """One page of the document: headings, bold text, bullets and links stay visible as marks."""
    text = re.search(rf"^(# {title}\n.*?)(?=^# |\Z)", TEXTS, re.M | re.S).group(1)
    text = re.sub(r"^\|[ \-|]+\|$", "", text, flags=re.M)  # the line below the table's head
    text = re.sub(r"\[([^\]]+)\]\((\S+?)\)", r"\1 <\2>", text)
    return flat(text.replace("|", " "))


def shown(function: str) -> str:
    """The same marks, read from the JSX of one page."""
    code = re.search(rf"^function {function}\(.*?^}}\n", PAGE, re.M | re.S).group(0)
    jsx = code[code.index("<>") + 2 : code.rindex("</>")]

    def table(match: re.Match) -> str:
        return " ".join(re.findall(r"'([^']*)'", match.group(0)))

    jsx = re.sub(r"<DataTable.*?/>", table, jsx, flags=re.S)
    # Like React: a line break next to a tag is no space, inside a text it is one.
    jsx = re.sub(r"\s*\n\s*(?=<)|(?<=>)\s*\n\s*", "", jsx)
    jsx = jsx.replace("{' '}", " ").replace("{app.name}", get_config().name)
    jsx = jsx.replace("<Contact operator={operator} />", "[Name] [Address] [Email] ")
    jsx = re.sub(r'<PageHeader title="([^"]+)" />', r"# \1 ", jsx)
    jsx = re.sub(r'<Section title="([^"]+)">', r" ## \1 ", jsx)
    jsx = re.sub(rf"<LastChanged>{DATE}</LastChanged>", " Last changed: [date]", jsx)
    jsx = re.sub(r'<Out href="([^"]+)">(.*?)</Out>', r"\2 <<\1>>", jsx, flags=re.S)
    jsx = re.sub(r"</?strong>", "**", jsx).replace("<li>", " - ")
    jsx = re.sub(r"(?<!<)</?(?:p|li|Bullets|Section)\b[^>]*>", " ", jsx)
    return flat(jsx.replace("<<", "<").replace(">>", ">"))


@pytest.mark.parametrize(
    ("title", "function"), [("Privacy notice", "Privacy"), ("Terms of use", "Terms")]
)
def test_page_repeats_the_final_wording(title, function):
    assert shown(function) == wanted(title)


def test_no_draft_is_left_and_gaps_only_mark_missing_operator_details():
    assert "Draft" not in PAGE and "probably 7 days" not in PAGE
    contact = re.search(r"^function Contact\(.*?^}\n", PAGE, re.M | re.S).group(0)
    assert PAGE.count("<Gap>") == contact.count("<Gap>") == 3
