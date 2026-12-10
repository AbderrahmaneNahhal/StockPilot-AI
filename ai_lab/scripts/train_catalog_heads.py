"""Train a compact supervised reranker and an evidence-constrained quantity selector."""

import argparse
from math import exp
from pathlib import Path
from statistics import mean
from time import perf_counter

import torch
from torch.nn import functional as F

from adaptation_attributes import baseline_fields, evidence_spans, improved_attributes, improved_fields
from adaptation_data import RUNS, passage, read_split, save_json
from app.modules.catalog.match_text import designation, fold, reference_key
from train_catalog_encoder import CommercialEncoder, batched_vectors


def match_features(row, item, cosine, extracted):
    words = designation(row["description"]).terms
    terms = designation(item["name"]).terms
    gold = item.get("attributes", {})
    assignments = improved_attributes(row["description"])
    overlap = {key for key in gold.keys() & assignments.keys() if gold[key] == assignments[key]}
    conflicts = {key for key in gold.keys() & assignments.keys() if gold[key] != assignments[key]}
    package = extracted.packaging
    brand = fold(item["brand"]) in fold(row["description"]).split()
    identifier = reference_key(row.get("reference"))
    ref_match = identifier and identifier in {reference_key(item["sku"]), reference_key(item.get("supplier_reference"))}
    return [float(cosine), len(words & terms) / max(len(words | terms), 1), len(overlap) / 5, len(conflicts) / 5,
            len(assignments.keys() - gold.keys()) / 5, float(brand), float(bool(ref_match)),
            float(bool(identifier and not ref_match)), float(bool(package and package in item["packs"])),
            float(bool(package and package not in item["packs"]))]


def prepare_pairs(encoder, catalogue, source):
    positives = [row for row in source if row["expected"]["product_id"] and row["negative_near"]]
    items = catalogue["products"]
    positions = {item["id"]: i for i, item in enumerate(items)}
    text = batched_vectors(encoder, [row["description"] for row in positives], query=True)
    products = batched_vectors(encoder, [passage(item) for item in items], query=False)
    distances = text @ products.T
    pairs = []
    for index, row in enumerate(positives):
        extracted = baseline_fields(row["text"], row["description"])
        truth = positions[row["expected"]["product_id"]]
        first = match_features(row, items[truth], distances[index, truth], extracted)
        for negative in [*row["negative_near"], *row["negative_easy"][:2]]:
            i = positions[negative]
            feature = match_features(row, items[i], distances[index, i], extracted)
            pairs.append([a - b for a, b in zip(first, feature, strict=True)])
    return torch.tensor(pairs, dtype=torch.float32)


def train_ranker(train, train_rows, val, val_rows, seed):
    encoder = CommercialEncoder("cpu")
    positives = prepare_pairs(encoder, train, train_rows)
    validation = prepare_pairs(encoder, val, val_rows)
    torch.manual_seed(seed)
    model = torch.nn.Linear(positives.shape[1], 1, bias=False)
    tracker = []
    best, best_value, best_epoch = None, (-1., -float("inf")), 0
    optimizer = torch.optim.AdamW(model.parameters(), lr=.04)
    for epoch in range(1, 61):
        optimizer.zero_grad()
        loss = F.softplus(-model(positives)).mean()
        loss.backward()
        optimizer.step()
        with torch.no_grad():
            scores = model(validation)
            quality = ((scores > 0).float().mean().item(), -F.softplus(-scores).mean().item())
            tracker.append({"epoch": epoch, "loss": float(loss.detach()), "validation_pair_accuracy": quality[0],
                            "validation_loss": -quality[1]})
            if quality > best_value:
                best, best_value, best_epoch = model.weight.detach().view(-1).tolist(), quality, epoch
    return {"weights": best, "best_epoch": best_epoch, "training_pairs": len(positives), "validation_pairs": len(validation),
            "history": tracker, "encoder_resources": encoder.resources()}


def prepare_quantity(rows):
    examples = []
    for row in rows:
        truth = row["spans"].get("quantity") if row["expected"]["quantity"] is not None else None
        for candidate in evidence_spans(row["text"])[0]:
            examples.append((candidate["features"], int(truth == list(candidate["span"]))))
    x, y = zip(*examples, strict=True)
    return torch.tensor(x), torch.tensor(y, dtype=torch.float32)


def make_extractor(payload, threshold=None):
    weights, bias = payload["weights"], payload["bias"]
    cutoff = payload.get("threshold", .5) if threshold is None else threshold

    def score(rows):
        return [1 / (1 + exp(-max(-30., min(30., bias + sum(a * b for a, b in zip(weights, item["features"], strict=True)))))) >= cutoff
                or item["value"] is None for item in rows]

    return score


def train_quantity(train_rows, val_rows, seed):
    x, y = prepare_quantity(train_rows)
    validation, truth = prepare_quantity(val_rows)
    torch.manual_seed(seed + 1)
    model = torch.nn.Linear(x.shape[1], 1)
    optimizer = torch.optim.AdamW(model.parameters(), lr=.04)
    tracker = []
    for epoch in range(1, 81):
        optimizer.zero_grad()
        loss = F.binary_cross_entropy_with_logits(model(x).flatten(), y)
        loss.backward()
        optimizer.step()
        if epoch == 1 or epoch % 5 == 0:
            with torch.no_grad():
                logit = model(validation).flatten()
                tracker.append({"epoch": epoch, "loss": float(loss.detach()), "validation_loss":
                                float(F.binary_cross_entropy_with_logits(logit, truth))})
    payload = {"weights": model.weight.detach().flatten().tolist(), "bias": float(model.bias.detach()), "history": tracker,
               "train_spans": len(x), "validation_spans": len(validation)}
    thresholds = []
    for limit in (.5, .65, .8, .9):
        chooser = make_extractor(payload, limit)
        found = [improved_fields(row["text"], row["description"], chooser).quantity for row in val_rows]
        expected = [row["expected"]["quantity"] for row in val_rows]
        ratios = {"threshold": limit, "exact": mean(a == b for a, b in zip(found, expected, strict=True)),
                  "false_on_missing": sum(a is not None and b is None for a, b in zip(found, expected, strict=True))}
        thresholds.append(ratios)
    choice = max(thresholds, key=lambda row: (-row["false_on_missing"], row["exact"], row["threshold"]))
    return {**payload, "threshold": choice["threshold"], "threshold_comparison": thresholds}


def fit(seed, output):
    start = perf_counter()
    train, train_rows, digest = read_split("train")
    val, val_rows, _ = read_split("validation")
    ranker = train_ranker(train, train_rows, val, val_rows, seed)
    quantities = train_quantity(train_rows, val_rows, seed)
    save_json(output, {"seed": seed, "dataset": digest, "ranker": ranker, "quantity": quantities,
                       "seconds": perf_counter() - start})
    print("reranker validation", ranker["history"][ranker["best_epoch"] - 1], "quantity thresholds", quantities["threshold_comparison"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path, default=RUNS / "heads.json")
    args = parser.parse_args()
    fit(args.seed, args.output)
