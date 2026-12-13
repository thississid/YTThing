import re
from collections import Counter
from datetime import UTC, datetime

RULES = {
    "AI and Machine Learning": "artificial intelligence|machine learning|llm|deep learning|ai",
    "Programming and Software Engineering": "programming|coding|software|python|javascript|developer",
    "Technology and Gadgets": "tech|gadgets|smartphones|electronics|hardware|technology",
    "Career and Education": "career|education|university|learning|interview",
    "Finance and Investing": "investing|finance|stocks|money|economics",
    "Fitness and Health": "fitness|workouts|nutrition|health|yoga",
    "Movies and Entertainment": "movies|film|cinema|entertainment",
    "Gaming": "gaming|gameplay|speedrun|minecraft|esports",
    "Music": "music|guitar|songs|piano|jazz",
    "News and Politics": "news|politics|elections|journalism",
    "Podcasts": "podcast|podcasts",
    "Travel": "travel|backpacking|destinations|hiking",
    "Lifestyle": "lifestyle|home|fashion|cooking|beauty",
    "Comedy": "comedy|stand-up|sketches|humor",
    "Miscellaneous": "",
}


def suggest(name, description):
    corpus = f"{name} {description}".lower()
    scores = {category: len(set(re.findall(rf"\b(?:{words})\b", corpus)))
              for category, words in RULES.items() if words}
    winner = max(scores, key=scores.get)
    return winner if scores[winner] else None


def age(date):
    return (datetime.now(UTC) - datetime.fromisoformat(date)).days if date else None


def decorate(subscriptions, prefs):
    def subject(row):
        return row["override"] or row["suggestion"]

    def terms(row):
        return frozenset(re.findall(r"[a-z0-9]{4,}", row["name"].lower()))

    counts = Counter((subject(row), terms(row)) for row in subscriptions if terms(row))
    for row in subscriptions:
        category = subject(row)
        upload_age = age(row["uploaded"])
        subscription_age = age(row["subscribed"])
        inactive = upload_age is not None and upload_age >= prefs.get("months", 12) * 30.44
        related = bool(category and counts[category, terms(row)] > 1)
        row["category"] = category
        row["activity"] = (
            "Unavailable" if not row["available"] else "Unknown" if upload_age is None
            else "Potentially inactive" if inactive else "Active"
        )
        reasons = []
        if not row["available"]:
            reasons.append("YouTube did not return channel details.")
        elif inactive:
            reasons.append(f"Last public upload was {upload_age} days ago.")
        elif upload_age is None:
            reasons.append("Latest public upload is unknown.")
        if related:
            reasons.append("Another channel has matching title terms in this category. Check for overlap.")
        if subscription_age is not None and subscription_age >= 730:
            reasons.append("Subscribed for at least two years.")
        if category in prefs.get("keep", []):
            recommendation = "Keep"
            reasons.append(f"You marked {category} as a category to keep.")
        elif category in prefs.get("review", []):
            recommendation = "Unsubscribe Candidate" if inactive or not row["available"] else "Review"
            reasons.append(f"You marked {category} as a category to review.")
        elif inactive or not row["available"] or related:
            recommendation = "Review"
        elif category and upload_age is not None:
            recommendation = "Keep"
            reasons.append("Categorized with recent uploads and no overlap detected.")
        else:
            recommendation = "Unclassified"
            if not category:
                reasons.append("No category match yet.")
        row.update(recommendation=recommendation, reasons=reasons)
    return subscriptions
