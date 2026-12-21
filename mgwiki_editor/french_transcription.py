"""Deterministic rendering of the project's simplified French IPA."""

import re
import unicodedata

from .core import GuardError, digest, json_bytes

VERSION = 1
VOWELS = {
    "a": "a",
    "ɑ": "a",
    "e": "e",
    "ɛ": "e",
    "i": "i",
    "o": "ô",
    "ɔ": "ô",
    "u": "o",
    "y": "o",
    "ə": "e",
    "ø": "e",
    "œ": "e",
    "ɑ̃": "an",
    "ɛ̃": "en",
    "ɔ̃": "ôn",
    "œ̃": "en",
}
CONSONANTS = {
    **{c: c for c in "bdfgklmnprstvz"},
    "ɡ": "g",
    "ʁ": "r",
    "ʀ": "r",
    "ɲ": "ni",
    "ŋ": "ng",
    "ʃ": "s",
    "ʒ": "z",
    "w": "o",
    "ɥ": "o",
    "j": "i",
}
PHONES = VOWELS | CONSONANTS
TOKEN = re.compile("|".join(map(re.escape, sorted(PHONES, key=lambda p: (-len(p), p)))))
MEDIAL_VOWELS = re.compile(r"[aeioô]+")
MEDIAL_CONSONANTS = re.compile(r"[^aeioô]+")
VOWEL_PAIRS = frozenset({"ai", "ao", "ea", "ia", "ie", "io", "iô", "oa", "oe", "oi", "ôa"})
CONSONANT_PAIRS = frozenset(
    {
        "dr",
        "dz",
        "mb",
        "mp",
        "nd",
        "ng",
        "nk",
        "nt",
        "nz",
        "tr",
        "ts",
        "ndr",
        "nts",
        "ntr",
    }
)
GEMINATES = re.compile(r"([^aeioô])\1+")
FINAL_VOWEL = "a"
RULE_SHA256 = digest(
    json_bytes(
        {
            "version": VERSION,
            "phones": PHONES,
            "vowel_pairs": sorted(VOWEL_PAIRS),
            "consonant_clusters": sorted(CONSONANT_PAIRS),
            "geminates": GEMINATES.pattern,
            "final_vowel": FINAL_VOWEL,
        }
    )
)


def render_french_ipa(ipa: str) -> dict:
    """Render one pronunciation, or reject unlisted phones and output clusters."""
    phones = unicodedata.normalize("NFC", ipa.strip())
    if phones.startswith("/") and phones.endswith("/"):
        phones = phones[1:-1]
    syllables = phones.split(".")
    trace = []
    for syllable in syllables:
        tokens = TOKEN.findall(syllable)
        if "".join(tokens) != syllable or not any(token in VOWELS for token in tokens):
            raise GuardError(f"Unsupported simplified French IPA syllable: {syllable!r}.")
        trace.extend((token, PHONES[token]) for token in tokens)
    mapped = "".join(output for _, output in trace)
    collapsed = GEMINATES.sub(r"\1", mapped)
    output = collapsed if collapsed[-1] in "aeioô" else collapsed + FINAL_VOWEL
    for pattern, allowed in ((MEDIAL_VOWELS, VOWEL_PAIRS), (MEDIAL_CONSONANTS, CONSONANT_PAIRS)):
        for cluster in pattern.findall(output):
            if len(cluster) > 1 and cluster not in allowed:
                raise GuardError(f"Unsupported Malagasy cluster: {cluster!r} in {output!r}.")
    return {
        "version": VERSION,
        "rule_sha256": RULE_SHA256,
        "ipa": phones,
        "mapping": [list(pair) for pair in trace],
        "mapped": mapped,
        "collapsed": collapsed,
        "expression": output,
    }
