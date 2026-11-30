#!/usr/bin/env python3
"""Defend Your Weirdest Food Combo in One Line.

A deterministic entry builder for the make.fun bounty
"Defend Your Weirdest Food Combo in One Line".

The program keeps three hand-written one-line defences, scores each one
against the judge brief's five criteria (in the brief's own order of
importance), picks the best-scoring line, validates it against the
competition gate (UTF-8 text, 1 to 199 characters, not only whitespace)
and writes it to /output/entry.txt.

Pure Python 3 standard library. No network, no randomness, no files
read from outside this program: the same run always writes the same
bytes, so the two grading runs agree exactly.

Judge brief criteria, most important first:
  1. Defence -- names the weird pairing and why the foods belong together.
  2. Persuasion -- a concrete reason it works (texture, temperature,
     contrast, memory) that makes a reader want to try it.
  3. Wit -- funnier or more delightfully surprising in how it argues.
  4. Originality -- a combination and angle the judge has not read before.
  5. Craft -- one tight, vivid sentence, no wasted words, no bare list.
"""

import os
import re
import sys
from pathlib import Path

# Where the graded program must write its single line. The harness
# mounts /output in the sandbox; ENTRY_OUTPUT lets a local run point
# the same code at a scratch file without changing behaviour.
OUTPUT_PATH = Path(os.environ.get("ENTRY_OUTPUT", "/output/entry.txt"))

# Gate limits from the competition rules: 1 to 199 characters, and the
# text must contain something other than whitespace.
GATE_MIN_CHARS = 1
GATE_MAX_CHARS = 199


class Draft:
    """One candidate line, plus the facts the scorer needs about it."""

    def __init__(self, combo_id, text, foods, originality):
        self.combo_id = combo_id
        self.text = text
        # The two foods being paired, as lowercase token lists, so the
        # scorer can check the line actually names both of them.
        self.foods = foods
        # Originality base score (0-10), a documented judgement call:
        # fries in a milkshake is the first answer everyone gives, so it
        # scores low; peanut butter and pickles is a known deli oddity;
        # soy sauce on ice cream is a real but rarely mentioned pairing.
        self.originality = originality

    def __repr__(self):  # pragma: no cover - debugging aid only
        return "Draft(%r, %d chars)" % (self.combo_id, len(self.text))


# The three candidate defences. Each is one sentence, names both foods,
# and argues from a concrete reason: salt/umami, temperature contrast,
# or texture contrast. None of them reuses the brief's own examples
# (pickles in a milkshake, ketchup on eggs, cereal with orange juice).
DRAFTS = [
    Draft(
        combo_id="soy-sauce-ice-cream",
        text=(
            "Soy sauce on vanilla ice cream is salted caramel with a "
            "passport: the salt wakes the vanilla up, the umami makes it "
            "taste twice as rich, and the bowl empties before your brain "
            "catches up."
        ),
        foods=[["soy", "sauce"], ["vanilla", "ice", "cream"]],
        originality=9.0,
    ),
    Draft(
        combo_id="fries-milkshake",
        text=(
            "A hot fry dunked in a cold milkshake is a peace treaty "
            "between salt and sweet: the shake cools the fry, the fry "
            "gives the shake a backbone, and suddenly you are eating "
            "dessert and dinner at once."
        ),
        foods=[["fry"], ["milkshake"]],
        originality=4.0,
    ),
    Draft(
        combo_id="peanut-butter-pickles",
        text=(
            "Peanut butter and pickles on toast is the sandwich that "
            "argues with itself: creamy, crunchy, salty, sour, and it "
            "settles every argument in your favour."
        ),
        foods=[["peanut", "butter"], ["pickles"]],
        originality=6.0,
    ),
]


# ---------------------------------------------------------------------------
# Scorer
# ---------------------------------------------------------------------------
# Each criterion scores 0-10 and is combined with weights that follow the
# judge brief's own order: defence first, then persuasion, wit,
# originality, craft last. Everything is fixed lexicon matching over the
# draft text, so the scores are identical on every run.

WEIGHTS = {
    "defence": 0.30,
    "persuasion": 0.25,
    "wit": 0.20,
    "originality": 0.15,
    "craft": 0.10,
}

# Words that carry a causal or explanatory link between the pairing and
# its payoff: without one of these the line names foods but argues nothing.
REASON_CONNECTORS = (
    "because", "so", "makes", "make", "wakes", "gives", "give", "cools",
    "cool", "settles", "settle", "turns", "means", "lets", "is",
)

# Concrete sensory reasons a pairing works: flavour, temperature and
# texture words a reader can actually picture or taste.
SENSE_WORDS = (
    "salt", "salty", "sweet", "sour", "umami", "rich", "hot", "cold",
    "cool", "warm", "creamy", "crunchy", "crunch", "crisp", "smooth",
    "melts", "melt", "backbone", "bite", "tang", "bitter", "savory",
    "favour", "flavour", "flavor", "texture", "temperature", "contrast",
)

# Delight markers: similes, personification and punch-line turns that make
# a defence funny rather than merely factual.
WIT_MARKERS = (
    "passport", "peace treaty", "argues with itself", "wakes",
    "before your brain", "twice as", "at once", "dessert and dinner",
    "settles every argument", "empty", "empties",
)

# Padding words that add nothing to a one-line defence.
FILLER_WORDS = ("just", "really", "very", "actually", "literally", "quite")


def _lower_words(text):
    """Lowercase word tokens, splitting on anything that is not a letter."""
    return re.findall(r"[a-z]+", text.lower())


def _contains_phrase(text, phrase):
    return phrase in text.lower()


def score_defence(draft):
    """0-10: does the line name both foods and argue why they fit?

    4 points for naming both foods, 3 for a reason connector, 3 for
    stating what the pairing does (a verb of effect rather than a list).
    """
    lowered = draft.text.lower()
    named = sum(
        1 for food in draft.foods
        if all(_contains_phrase(lowered, token) for token in food)
    )
    points = 2.0 * named
    words = set(_lower_words(draft.text))
    if words & set(REASON_CONNECTORS):
        points += 3.0
    if any(verb in words for verb in ("is", "makes", "gives", "settles")):
        points += 3.0
    return min(10.0, points)


def score_persuasion(draft):
    """0-10: how many distinct concrete reasons does the line give?

    Each distinct sensory word is worth 2.5 points, capped at 10: a line
    that leans on one adjective scores 2.5, one that stacks flavour,
    temperature and texture scores the full 10.
    """
    words = set(_lower_words(draft.text))
    hits = [word for word in SENSE_WORDS if word in words]
    return min(10.0, 2.5 * len(hits))


def score_wit(draft):
    """0-10: does the line make its case with a surprising turn?

    Each distinct wit marker is worth 3 points, capped at 10, so a line
    needs three separate delightful turns for a perfect wit score.
    """
    lowered = draft.text.lower()
    hits = [marker for marker in WIT_MARKERS if marker in lowered]
    return min(10.0, 3.0 * len(hits))


def score_craft(draft):
    """0-10: one tight sentence, well sized, with no wasted words.

    4 points for being exactly one sentence (a single terminal period),
    3 for landing in the 90-190 character sweet spot (scaled down
    outside it), 3 for carrying no filler words.
    """
    text = draft.text.strip()
    points = 0.0
    if text.endswith(".") and text.count(".") == 1:
        points += 4.0
    length = len(text)
    if 90 <= length <= 190:
        points += 3.0
    elif 70 <= length < 90 or 190 < length <= GATE_MAX_CHARS:
        points += 1.5
    words = set(_lower_words(text))
    if not (words & set(FILLER_WORDS)):
        points += 3.0
    return min(10.0, points)


def score_draft(draft):
    """Score one draft on all five criteria and combine them."""
    parts = {
        "defence": score_defence(draft),
        "persuasion": score_persuasion(draft),
        "wit": score_wit(draft),
        "originality": draft.originality,
        "craft": score_craft(draft),
    }
    total = sum(parts[name] * WEIGHTS[name] for name in WEIGHTS)
    return parts, round(total, 2)


def pick_best(drafts):
    """Return (draft, parts, total) for the best draft.

    Highest weighted total wins; on an exact tie the shorter text wins,
    matching the competition's own tie-break (smaller text first).
    """
    ranked = []
    for draft in drafts:
        parts, total = score_draft(draft)
        ranked.append((total, -len(draft.text), draft, parts))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    total, _neg_len, draft, parts = ranked[0]
    return draft, parts, total


# ---------------------------------------------------------------------------
# Gate validator
# ---------------------------------------------------------------------------
# Mirrors the sealed gate exactly: the entry must be UTF-8 text of 1 to
# 199 characters and must not be only whitespace. Anything else is never
# judged, so the program refuses to write it.


def gate_ok(text):
    """Return (valid, reason): True only if the text passes the gate."""
    if not isinstance(text, str):
        return False, "entry is not text"
    if len(text) < GATE_MIN_CHARS:
        return False, "entry is empty"
    if len(text) > GATE_MAX_CHARS:
        return False, "entry is %d chars, over the 199 limit" % len(text)
    if not text.strip():
        return False, "entry is only whitespace"
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False, "entry is not valid UTF-8 text"
    return True, "valid"


def write_entry(text, path=OUTPUT_PATH):
    """Write the chosen line as UTF-8 with no trailing newline.

    No trailing newline: the gate counts characters, and a stray newline
    would be a character the line does not need.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def main(argv=None):
    """Score the drafts, gate the winner, write it, report the scores."""
    scored = []
    for draft in DRAFTS:
        parts, total = score_draft(draft)
        scored.append((draft, parts, total))

    winner, parts, total = pick_best(DRAFTS)

    valid, reason = gate_ok(winner.text)
    if not valid:
        print("gate FAILED for %s: %s" % (winner.combo_id, reason),
              file=sys.stderr)
        return 1

    out_path = write_entry(winner.text)

    # Human-readable report on stdout; the graded artifact is only the
    # file itself, so nothing here can leak into the entry.
    for draft, draft_parts, draft_total in scored:
        mark = " <-- chosen" if draft is winner else ""
        print("%s (%d chars): %.2f%s"
              % (draft.combo_id, len(draft.text), draft_total, mark))
        for name in WEIGHTS:
            print("    %-12s %.1f" % (name, draft_parts[name]))
    print("wrote %s (%d chars, %s)"
          % (out_path, len(winner.text), reason))
    print("entry: %s" % winner.text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
