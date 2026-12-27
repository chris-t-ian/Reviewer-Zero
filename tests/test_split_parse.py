import json

import numpy as np
import pytest
from reviewer_zero.checks.split.parse import UploadError, parse_split
from reviewer_zero.core.config import get_config
from splits import texts, to_csv

CFG = get_config().split
A, B = texts(120, 1), texts(110, 2)


def jsonl(rows):
    return "\n".join(json.dumps(r) for r in rows).encode()


def test_csv_round_trip_keeps_groups_apart():
    s = parse_split(to_csv(A, B), CFG)
    assert (s.members, s.nonmembers) == (A, B)


@pytest.mark.parametrize(
    ("yes", "no"), [(True, False), (1, 0), ("Yes", "No"), ("member", "non-member"), (1.0, 0.0)]
)
def test_jsonl_member_spellings(yes, no):
    rows = [{"text": t, "member": yes} for t in A] + [{"text": t, "member": no} for t in B]
    s = parse_split(jsonl(rows), CFG)
    assert (s.members, s.nonmembers) == (A, B)


def test_named_columns_semicolons_and_bom():
    raw = "\ufeffBody;Seen\n" + "".join(f"{t};1\n" for t in A) + "".join(f"{t};0\n" for t in B)
    s = parse_split(raw.encode(), CFG, "body", "seen")
    assert (s.members, s.nonmembers) == (A, B)


def test_multiline_texts_and_long_texts():
    s = parse_split(to_csv(["x\ny " * 3000, *A], B), CFG)
    assert len(s.members[0]) == CFG.max_chars and s.n_cut == 1


def test_large_groups_are_sampled_down_but_counted():
    s = parse_split(to_csv(texts(1500, 3), B), CFG)
    assert len(s.members) == CFG.max_per_group and s.n_members_total == 1500
    assert len(set(s.members)) == CFG.max_per_group


def test_empty_texts_are_skipped():
    assert parse_split(to_csv([*A, " ", ""], B), CFG).n_empty == 2


def test_copies_are_left_out_and_counted():
    s = parse_split(to_csv([*A, *A, B[0]], [*B, B[1]]), CFG)
    assert (s.members, s.nonmembers) == (A, B[1:])
    assert (s.n_repeated, s.n_in_both) == (len(A) + 1, 1)


def test_texts_with_the_same_beginning_count_as_copies():
    long = "word " * 1000
    s = parse_split(to_csv([long + "a", long + "b", *A], B), CFG)
    assert s.n_repeated == 1 and s.n_cut == 2


def test_kept_texts_do_not_depend_on_row_order():
    """Members come first in most files; that must not decide which side keeps a shared text."""
    stock = texts(40, 9)
    rows = [(t, "yes") for t in [*A, *stock, *stock[:20]]] + [(t, "no") for t in [*B, *stock[10:]]]
    kept = []
    for seed in range(3):
        order = np.random.default_rng(seed).permutation(len(rows)) if seed else range(len(rows))
        raw = "text,member\n" + "".join(f"{rows[i][0]},{rows[i][1]}\n" for i in order)
        s = parse_split(raw.encode(), CFG)
        kept.append((set(s.members), set(s.nonmembers)))
    assert kept[0] == kept[1] == kept[2] == ({*A, *stock[:10]}, set(B))


def test_crafted_lines_are_refused_before_they_are_unpacked():
    with pytest.raises(UploadError, match="Line 1 is longer"):
        parse_split(b'{"a":[' + b"[]," * 1_000_000 + b"[]]}", CFG)
    with pytest.raises(UploadError, match="more than 1000 columns"):
        parse_split(b"a," * 1_000_000 + b"\n", CFG)


MARK = "SECRETMARKER"


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "empty"),
        (b"\xff\xfe\x00a", "UTF-8"),
        (to_csv(A[:99], B), "at least 100"),
        (f"words,member\n{MARK},yes\n".encode(), "No text column"),
        (f"text,who\n{MARK},yes\n".encode(), "No member column"),
        (f"text,member\n{MARK},{MARK}\n".encode(), "Row 2"),
        (f"text,member\n{MARK},b,yes\n".encode(), "Row 2 has 3 columns"),
        (f'text,member\n"{MARK}"x,yes\n'.encode(), "breaks near line"),
        (f'{{"text": "{MARK}"'.encode(), "Line 1 is not valid JSON"),
        (f'{{"text": ["{MARK}"], "member": 1}}'.encode(), "does not contain text"),
        (f'[{{"text": "{MARK}"}}]'.encode(), "one JSON list"),
        (b"[" * 100_000, "one JSON list"),
        (b'{"a":' * 100_000, "Line 1"),
    ],
)
def test_bad_files_get_a_clear_message_without_content(raw, message):
    with pytest.raises(UploadError, match=message) as e:
        parse_split(raw, CFG)
    assert MARK not in str(e.value)


def test_unknown_named_column():
    with pytest.raises(UploadError, match="name you gave for the text column"):
        parse_split(to_csv(A, B), CFG, text_column="nope")
