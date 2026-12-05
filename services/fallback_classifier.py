"""
Simple, explainable keyword classifier.

This is the safety net that keeps ExposureEcho working when Gemini is not
configured, times out, or returns something unexpected. It is intentionally
straightforward rule matching rather than a machine-learning model.
"""

import re

ALLOWED_CATEGORIES = [
    "Air Pollution",
    "Water Pollution",
    "Noise Pollution",
    "Dust Pollution",
    "Waste Dumping",
    "Other",
]

# Each category has a list of lowercase trigger words / short phrases.
# Reports are scored by how many triggers they contain; the highest score wins.
KEYWORD_RULES = {
    "Air Pollution": [
        "smoke", "exhaust", "fume", "fumes", "emission", "emissions", "smog",
        "burning", "burn", "chimney", "vehicle", "vehicles", "factory smoke",
        "gas leak", "strong smell", "chemical smell", "polluted air",
    ],
    "Water Pollution": [
        "sewage", "sewer", "wastewater", "effluent", "drain", "drainage",
        "river", "lake", "pond", "stream", "water", "oil spill", "chemical",
        "contaminated", "stagnant", "foam", "algae",
    ],
    "Noise Pollution": [
        "noise", "loud", "sound", "speaker", "horn", "horns", "drill",
        "drilling", "music", "traffic noise", "construction noise", "barking",
        "generator noise", "unbearable noise",
    ],
    "Dust Pollution": [
        "dust", "dusty", "cement", "sand", "powder", "debris", "particulate",
        "construction dust", "road dust", "coal dust",
    ],
    "Waste Dumping": [
        "garbage", "trash", "waste", "dumping", "dump", "dump site", "litter",
        "littering", "plastic", "rubbish", "bin", "landfill", "rotting",
        "smelly garbage", "open dumping",
    ],
}

# Tie-breaking order when two categories score equally.
TIE_ORDER = [
    "Air Pollution",
    "Water Pollution",
    "Noise Pollution",
    "Dust Pollution",
    "Waste Dumping",
]

STOPWORDS = {
    "the", "and", "there", "this", "that", "with", "from", "have", "has",
    "near", "very", "much", "lots", "lot", "are", "was", "were", "been",
    "into", "around", "please", "people", "area", "day", "days", "time",
    "because", "which", "when", "where", "what", "will", "would", "could",
    "should", "about", "them", "they", "their", "also", "than", "then",
    "some", "many", "more", "most", "like", "just", "over", "under",
}


def _tokenize(text):
    return re.findall(r"[a-zA-Z][a-zA-Z\-']+", text.lower())


def _match_terms(text, terms):
    """Return the trigger terms that occur in the text."""
    matches = []
    for term in terms:
        if " " in term:
            if term in text:
                matches.append(term)
        elif re.search(r"\b" + re.escape(term) + r"\b", text):
            matches.append(term)
    return matches


def extract_keywords(description, matched_terms):
    """Pick a few useful keywords with a simple frequency-based fallback."""
    keywords = []
    for term in matched_terms:
        if term not in keywords:
            keywords.append(term)

    if len(keywords) < 4:
        counts = {}
        for word in _tokenize(description):
            if len(word) < 4 or word in STOPWORDS:
                continue
            counts[word] = counts.get(word, 0) + 1
        for word, _count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            if word not in keywords:
                keywords.append(word)
            if len(keywords) >= 5:
                break

    return keywords[:6]


def make_summary(description, category):
    """Create a short, neutral summary from the report text."""
    cleaned = " ".join(description.strip().split())
    first_sentence = re.split(r"(?<=[.!?])\s+", cleaned)[0]
    excerpt = first_sentence[:180]
    if len(first_sentence) > 180:
        excerpt += "..."
    if category == "Other":
        return f"Community report: {excerpt}"
    return f"Community report suggesting possible {category.lower()}: {excerpt}"


def classify_report(description):
    """
    Classify a description using keyword rules.

    Returns a dict with: category, summary, keywords, source.
    """
    text = (description or "").lower()
    scores = {}
    matched_by_category = {}

    for category, terms in KEYWORD_RULES.items():
        matches = _match_terms(text, terms)
        if matches:
            # Multi-word phrases are stronger signals than single words.
            score = sum(2 if " " in term else 1 for term in matches)
            scores[category] = score
            matched_by_category[category] = matches

    if scores:
        best_score = max(scores.values())
        winners = [c for c in TIE_ORDER if scores.get(c) == best_score]
        category = winners[0] if winners else max(scores, key=scores.get)
        matched_terms = matched_by_category.get(category, [])
    else:
        category = "Other"
        matched_terms = []

    return {
        "category": category,
        "summary": make_summary(description or "", category),
        "keywords": extract_keywords(description or "", matched_terms),
        "source": "Keyword Fallback",
    }
