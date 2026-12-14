
def get_risk_level(density="Medium"):
    """
    Map a known density category to a provisional risk category.

    The current confidence values are placeholders, not measured
    model probabilities. Validate the mapping after model training.
    """
    density_to_risk = {
        "Low": {
            "risk_level": "Low",
            "confidence": 90,
            "reason": "Low crowd density detected",
        },
        "Medium": {
            "risk_level": "Medium",
            "confidence": 87,
            "reason": "Moderate crowd density detected",
        },
        "High": {
            "risk_level": "High",
            "confidence": 92,
            "reason": "High crowd density detected",
        },
    }

    if density not in density_to_risk:
        raise ValueError(
            f"Unsupported density category: {density!r}"
        )

    return {
        **density_to_risk[density],
        "confidence_type": "placeholder",
    }
