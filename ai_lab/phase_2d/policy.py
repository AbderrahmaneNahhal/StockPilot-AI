"""Fit small confidence models and apply a fail-closed laboratory policy."""

from collections import defaultdict
from math import exp, isfinite


METHODS = ("logistic", "isotonic", "heuristic")
REASONS = {
    "extraction_error": ("ABSTAIN", "La commande n’a pas pu être découpée de façon fiable."),
    "conflicting_quantity": ("ABSTAIN", "Deux quantités incompatibles figurent sur la même ligne."),
    "conflicting_packaging": ("ABSTAIN", "Deux conditionnements incompatibles figurent sur la même ligne."),
    "product_conflict": ("ABSTAIN", "La référence, les attributs ou le conditionnement se contredisent."),
    "unknown_product": ("ABSTAIN", "Les éléments disponibles ne permettent pas d’identifier un article du catalogue."),
    "encoder_unavailable": ("ABSTAIN", "La recherche sémantique requise est indisponible."),
    "missing_description": ("CLARIFY", "Quel article faut-il commander ? Indiquez sa référence ou sa désignation."),
    "missing_quantity": ("CLARIFY", "Quelle quantité positive faut-il commander ?"),
    "invalid_quantity": ("CLARIFY", "Combien de conditionnements entiers faut-il commander ?"),
    "missing_packaging": ("CLARIFY", "Quel conditionnement faut-il utiliser pour cet article ?"),
    "ambiguous_packaging": ("CLARIFY", "Précisez le format commercial exact du conditionnement."),
    "ambiguous_product": ("CLARIFY", "Précisez la référence complète ou la variante de l’article."),
    "partial_reference": ("CLARIFY", "Quelle est la référence exacte de l’article ?"),
    "unverified_attributes": ("CLARIFY", "Précisez la référence qui correspond aux caractéristiques demandées."),
    "policy_unavailable": ("ABSTAIN", "Aucune politique expérimentale utilisable n’est disponible."),
    "below_threshold": ("ABSTAIN", "Les preuves disponibles donnent une confiance inférieure au seuil expérimental."),
}


def heuristic(values, weights):
    return sum(value * weight for value, weight in zip(values, weights, strict=True)) / sum(weights)


def sigmoid(value):
    if value >= 0:
        return 1 / (1 + exp(-value))
    odds = exp(value)
    return odds / (1 + odds)


def fit_logistic(values, labels, config):
    columns = [(1., *row) for row in values]
    coefficients = [0.] * len(columns[0])
    for _ in range(config["iterations"]):
        gradients = [0.] * len(coefficients)
        for row, target in zip(columns, labels, strict=True):
            residual = sigmoid(sum(w * x for w, x in zip(coefficients, row, strict=True))) - target
            for index, feature in enumerate(row):
                gradients[index] += residual * feature
        for index, gradient in enumerate(gradients):
            penalty = config["l2"] * coefficients[index] if index else 0.
            coefficients[index] -= config["step"] * (gradient / len(columns) + penalty)
    return coefficients


def fit_isotonic(scores, labels):
    ties = defaultdict(list)
    for score, label in zip(scores, labels, strict=True):
        ties[score].append(label)
    blocks = []
    for score, values in sorted(ties.items()):
        blocks.append([score, score, sum(values), len(values)])
        while len(blocks) > 1 and blocks[-2][2] * blocks[-1][3] > blocks[-1][2] * blocks[-2][3]:
            start, _, total, count = blocks[-2]
            _, end, other_total, other_count = blocks.pop()
            blocks[-1] = [start, end, total + other_total, count + other_count]
    return [(edge, total / count) for start, end, total, count in blocks for edge in sorted({start, end})]


def isotonic(knots, score):
    if score <= knots[0][0]:
        return knots[0][1]
    for (left, low), (right, high) in zip(knots, knots[1:]):
        if score <= right:
            return low + (high - low) * (score - left) / (right - left)
    return knots[-1][1]


def fit(rows, config):
    values = [row["features"] for row in rows]
    labels = [int(row["correct"]) for row in rows]
    counts = {str(target): labels.count(target) for target in (0, 1)}
    if not min(counts.values()):
        raise ValueError("Les deux classes sont nécessaires à la calibration.")
    weights = config["heuristic_weights"]
    model = {"class_counts": counts, "heuristic_weights": weights,
             "logistic": fit_logistic(values, labels, config["logistic"])}
    if min(counts.values()) >= config["isotonic_min_per_class"]:
        model["isotonic"] = fit_isotonic([heuristic(row, weights) for row in values], labels)
    return model


def probability(model, method, features):
    if method == "logistic":
        return sigmoid(sum(w * x for w, x in zip(model["logistic"], (1., *features), strict=True)))
    score = heuristic(features, model["heuristic_weights"])
    if method == "isotonic":
        return isotonic(model["isotonic"], score)
    if method == "heuristic":
        return score
    raise ValueError("Méthode de confiance inconnue.")


def decide(blockers, confidence, threshold):
    reasons = [{"line": line, "code": code, "message": REASONS[code][1]}
               for line, code in blockers]
    states = {REASONS[code][0] for _, code in blockers}
    if "ABSTAIN" in states:
        decision = "ABSTAIN"
    elif "CLARIFY" in states:
        decision = "CLARIFY"
    elif (confidence is None or threshold is None or not isfinite(confidence)
          or not isfinite(threshold) or not 0 <= confidence <= 1 or not 0 <= threshold <= 1):
        decision = "ABSTAIN"
        reasons.append({"line": None, "code": "policy_unavailable", "message": REASONS["policy_unavailable"][1]})
    elif confidence < threshold:
        decision = "ABSTAIN"
        reasons.append({"line": None, "code": "below_threshold", "message": REASONS["below_threshold"][1]})
    else:
        decision = "ACCEPT"
    return {"decision": decision, "confidence": confidence, "reasons": reasons,
            "human_validation_required": True}


def tune(rows, scores, gated, config):
    rules = config["pilot_constraints"]
    steps = config["threshold_grid_steps"]
    best = None
    for tick in range(steps + 1):
        threshold = tick / steps
        selected = [row for row, score in zip(rows, scores, strict=True)
                    if score >= threshold and (not gated or not row["blockers"])]
        if not selected:
            continue
        errors = sum(not row["correct"] for row in selected)
        unresolved = sum(row["unresolvable"] for row in selected)
        if errors / len(selected) > rules["max_empirical_risk"] or unresolved > rules["max_accepted_unresolvable"]:
            continue
        key = (len(selected), -errors, threshold)
        if best is None or key > best:
            best = key
    return {"threshold": best[2] if best else None, "accepted": best[0] if best else 0,
            "critical_errors": -best[1] if best else 0, "n": len(rows)}


def select(rows, model, config):
    thresholds = {}
    for method in METHODS:
        if method == "isotonic" and method not in model:
            continue
        scores = [probability(model, method, row["features"]) for row in rows]
        brier = sum((score - row["correct"]) ** 2 for score, row in zip(scores, rows, strict=True)) / len(rows)
        for gated in (False, True):
            name = method + ("_gated" if gated else "")
            thresholds[name] = {"method": method, "gated": gated, "brier": brier,
                                **tune(rows, scores, gated, config)}
    winner = min((name for name, item in thresholds.items() if item["gated"]),
                 key=lambda name: (-thresholds[name]["accepted"], thresholds[name]["brier"],
                                   METHODS.index(thresholds[name]["method"])))
    return {"selected": winner, "thresholds": thresholds, "model": model}
