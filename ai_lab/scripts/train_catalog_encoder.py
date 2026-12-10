"""Supervised contrastive adaptation of cached multilingual E5 on synthetic data."""

import argparse
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter

import torch
from torch import nn
from torch.nn import functional as F

from adaptation_data import PROTOCOL, PROTOCOL_PATH, RUNS, passage, read_split, save_json
from checkpoint_trust import load_authorized_checkpoint, remember_local_checkpoint
from retrieval_encoders import Encoder


class LowRankLinear(nn.Module):
    def __init__(self, original, rank, alpha):
        super().__init__()
        self.original = original
        self.a = nn.Parameter(torch.empty(rank, original.in_features, device=original.weight.device))
        self.b = nn.Parameter(torch.zeros(original.out_features, rank, device=original.weight.device))
        nn.init.kaiming_uniform_(self.a, a=5**0.5)
        self.scale = alpha / rank

    def forward(self, values):
        return self.original(values) + F.linear(F.linear(values, self.a), self.b) * self.scale


class CommercialEncoder(Encoder):
    def __init__(self, device, strategy="frozen"):
        super().__init__("e5", device)
        if self.metadata["revision"] != PROTOCOL["parent_revision"]:
            raise ValueError("La révision locale d’E5 diffère du modèle parent gelé.")
        options = PROTOCOL["training"]
        self.strategy = strategy
        if strategy == "full":
            return
        self.model.requires_grad_(False)
        layers = self.model.encoder.layer[-options["layers"]:]
        if strategy == "partial":
            for layer in layers:
                layer.requires_grad_(True)
        elif strategy == "lora":
            for layer in layers:
                attention = layer.attention.self
                for name in ("query", "value"):
                    setattr(attention, name, LowRankLinear(getattr(attention, name), options["rank"], options["alpha"]))

    def encode(self, queries, passages=()):
        inputs = [f"query: {value}" for value in queries] + [f"passage: {value}" for value in passages]
        batch = self.tokenizer(inputs, return_tensors="pt", truncation=True, padding=True,
                               max_length=PROTOCOL["training"]["max_tokens"]).to(self.device)
        hidden = self.model(**batch).last_hidden_state
        mask = batch.attention_mask[..., None]
        return F.normalize((hidden * mask).sum(1) / mask.sum(1).clamp(min=1), dim=-1)

    @torch.inference_mode()
    def text(self, values, *, query):
        return self.encode(values if query else [], [] if query else values).cpu().tolist()

    def trainable(self):
        return {name: tensor for name, tensor in self.model.named_parameters() if tensor.requires_grad}

    def load_weights(self, weights):
        current = self.trainable()
        if set(current) != set(weights):
            raise ValueError("Architecture spécialisée incompatible avec le checkpoint.")
        with torch.no_grad():
            for name, parameter in current.items():
                parameter.copy_(weights[name])
        self.model.eval()


def weights(encoder):
    return {name: values.detach().cpu().clone() for name, values in encoder.trainable().items()}


def atomic_checkpoint(path, payload):
    temporary = path.with_suffix(path.suffix + ".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)
    remember_local_checkpoint(path)


def checkpoint_encoder(path, device):
    payload = load_authorized_checkpoint(path, torch.load)
    if (payload["metadata"]["parent"] != PROTOCOL["parent_revision"] or
            payload["metadata"]["protocol"] != sha256(PROTOCOL_PATH.read_bytes()).hexdigest()):
        raise ValueError("Révision du modèle ou protocole différent du checkpoint.")
    encoder = CommercialEncoder(device, payload["metadata"]["strategy"])
    encoder.load_weights(payload["weights"])
    return encoder, payload["metadata"]


def batched_vectors(encoder, items, *, query, batch=16):
    return torch.tensor([vector for offset in range(0, len(items), batch)
                         for vector in encoder.text(items[offset:offset + batch], query=query)])


def retrieval_metrics(encoder, products, rows):
    selected = [row for row in rows if row["expected"]["product_id"]]
    catalog = sorted(products, key=lambda row: row["sku"])
    identifiers = {row["id"]: index for index, row in enumerate(catalog)}
    encoder.model.eval()
    queries = batched_vectors(encoder, [row["description"] for row in selected], query=True)
    references = batched_vectors(encoder, [passage(row) for row in catalog], query=False)
    scores = (queries @ references.T).argsort(dim=1, descending=True, stable=True)
    correct = torch.tensor([identifiers[row["expected"]["product_id"]] for row in selected])
    ranks = (scores == correct[:, None]).nonzero()[:, 1].float() + 1
    return {"cases": len(selected), "top1": (ranks == 1).float().mean().item(),
            "recall5": (ranks <= 5).float().mean().item(), "mrr": ranks.reciprocal().mean().item()}


def comparison(row, negative, rng):
    positive = row["expected"]["product_id"]
    easy = row["negative_easy"]
    near = row["negative_near"]
    pool = near if negative == "hard" and near else easy
    chosen = rng.sample(pool, 2)
    if positive in chosen or len(set(chosen)) != 2:
        raise ValueError("Négatifs incompatibles avec le positif.")
    return [positive, *chosen]


def train(args):
    setup = PROTOCOL["training"]
    training, rows, digest = read_split("train")
    validation, development, _ = read_split("validation")
    selected = [row for row in rows if row["expected"]["product_id"]]
    if args.smoke:
        selected = selected[:16]
        development = development[:12]
    batch = args.batch or setup["batch"]
    accumulation = args.accumulation or setup["accumulation"]
    records_per_step = batch * accumulation
    steps_per_epoch = ceil(len(selected) / records_per_step)
    metadata = {"strategy": args.strategy, "negative": args.negative, "seed": args.seed,
                "dataset": digest, "parent": PROTOCOL["parent_revision"],
                "protocol": sha256(PROTOCOL_PATH.read_bytes()).hexdigest(), "batch": batch, "accumulation": accumulation,
                "epochs": setup["epochs"], "smoke": args.smoke, "max_tokens": setup["max_tokens"],
                "learning_rate": setup["learning_rates"][args.strategy]}
    location = args.runs / args.run
    location.mkdir(parents=True, exist_ok=True)
    recent, best = location / "last.pt", location / "best.pt"
    if recent.exists() and not args.resume:
        raise ValueError("Le run existe déjà. Utilisez --resume ou choisissez un autre nom.")
    if args.resume and not recent.exists():
        raise ValueError("Reprise demandée sans checkpoint existant.")
    torch.manual_seed(args.seed)
    if args.device == "cuda":
        torch.cuda.manual_seed_all(args.seed)
    encoder = CommercialEncoder(args.device, args.strategy)
    trained = encoder.trainable()
    optimizer = torch.optim.AdamW(trained.values(), lr=metadata["learning_rate"], weight_decay=.01, foreach=False)
    texts = {item["id"]: passage(item) for item in training["products"]}
    start, scores, validations, best_mrr, best_step, no_gain = 0, [], [], -1., 0, 0
    seconds = 0.
    if args.resume:
        saved = load_authorized_checkpoint(recent, torch.load)
        if saved["metadata"] != metadata:
            raise ValueError("Configuration de reprise différente.")
        encoder.load_weights(saved["weights"])
        optimizer.load_state_dict(saved["optimizer"])
        start, scores, validations, best_mrr, best_step, no_gain = (saved[key] for key in
            ("step", "scores", "validation", "best_mrr", "best_step", "no_gain"))
        seconds = saved["seconds"]
    elif not args.smoke:
        initial = retrieval_metrics(encoder, validation["products"], development)
        validations.append({"step": 0, **initial})
        best_mrr = initial["mrr"]
        atomic_checkpoint(best, {"metadata": metadata, "weights": weights(encoder), "step": 0})
    end = args.until_step or steps_per_epoch * setup["epochs"]
    if args.smoke and not args.until_step:
        end = 2
    timer = perf_counter()
    for step in range(start, end):
        epoch, position = divmod(step, steps_per_epoch)
        order = list(selected)
        Random(args.seed * 1009 + epoch).shuffle(order)
        examples = order[position * records_per_step:(position + 1) * records_per_step]
        encoder.model.train()
        torch.manual_seed(args.seed * 10007 + step)
        optimizer.zero_grad(set_to_none=True)
        loss_value = 0.
        timestamp = perf_counter()
        for offset in range(0, len(examples), batch):
            group = examples[offset:offset + batch]
            rng = Random(args.seed * 131 + step * 37 + offset)
            targets = [identifier for row in group for identifier in comparison(row, args.negative, rng)]
            embeddings = encoder.encode([row["description"] for row in group], [texts[key] for key in targets])
            query, corpus = embeddings.split([len(group), len(group) * 3])
            similarities = (query.unsqueeze(1) * corpus.reshape(len(group), 3, -1)).sum(2)
            loss = F.cross_entropy(similarities / setup["temperature"], torch.zeros(len(group), dtype=torch.long, device=query.device))
            if not torch.isfinite(loss):
                raise RuntimeError("Perte contrastive non finie.")
            fraction = len(group) / len(examples)
            (loss * fraction).backward()
            loss_value += float(loss.detach()) * fraction
        grad_norm = float(torch.nn.utils.clip_grad_norm_(trained.values(), 1., error_if_nonfinite=True))
        optimizer.step()
        encoder.synchronize()
        scores.append({"step": step + 1, "loss": loss_value, "gradient_norm": grad_norm, "seconds": perf_counter() - timestamp})
        completed = step + 1
        epoch_complete = completed % steps_per_epoch == 0
        if epoch_complete and not args.smoke:
            quality = retrieval_metrics(encoder, validation["products"], development)
            validations.append({"step": completed, **quality})
            print(f"{args.run} step={completed} loss={loss_value:.4f} validation MRR={quality['mrr']:.4f}", flush=True)
            if quality["mrr"] > best_mrr + 1e-8:
                best_mrr, best_step, no_gain = quality["mrr"], completed, 0
                atomic_checkpoint(best, {"metadata": metadata, "weights": weights(encoder), "step": best_step})
            else:
                no_gain += 1
        if epoch_complete or completed == end or no_gain >= setup["patience"]:
            atomic_checkpoint(recent, {"metadata": metadata, "weights": weights(encoder), "optimizer": optimizer.state_dict(),
                "step": completed, "scores": scores, "validation": validations, "best_mrr": best_mrr, "best_step": best_step,
                "no_gain": no_gain, "seconds": seconds + perf_counter() - timer})
        if no_gain >= setup["patience"]:
            break
    report = {"metadata": metadata, "parameters": sum(tensor.numel() for tensor in trained.values()),
              "steps": len(scores), "best_step": best_step, "validation": validations, "training": scores,
              "seconds": seconds + perf_counter() - timer, "median_step_seconds": median(row["seconds"] for row in scores),
              "resources": encoder.resources(), "best_bytes": best.stat().st_size if best.exists() else None,
              "last_bytes": recent.stat().st_size}
    save_json(location / "metrics.json", report)
    print(json.dumps({key: value for key, value in report.items() if key not in {"training", "validation"}}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--runs", type=Path, default=RUNS)
    parser.add_argument("--strategy", choices=("lora", "partial", "full"), default="lora")
    parser.add_argument("--negative", choices=("easy", "hard"), default="hard")
    parser.add_argument("--seed", type=int, choices=tuple(PROTOCOL["seeds"]), default=17)
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--until-step", type=int)
    parser.add_argument("--batch", type=int)
    parser.add_argument("--accumulation", type=int)
    args = parser.parse_args()
    if not args.run.replace("-", "").isalnum():
        parser.error("Nom de run invalide.")
    train(args)
