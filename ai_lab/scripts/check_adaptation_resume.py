"""Compare a resumed two-step training smoke test to the uninterrupted witness."""

import argparse
from pathlib import Path

import torch

from adaptation_data import RUNS, save_json
from checkpoint_trust import load_authorized_checkpoint


def identical(a, b):
    if isinstance(a, torch.Tensor):
        return isinstance(b, torch.Tensor) and torch.equal(a, b)
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(identical(value, b[key]) for key, value in a.items())
    if isinstance(a, (tuple, list)):
        return isinstance(b, type(a)) and len(a) == len(b) and all(identical(x, y) for x, y in zip(a, b, strict=True))
    return a == b


def check(root):
    direct, resumed = (load_authorized_checkpoint(root / name / "last.pt", torch.load)
                       for name in ("smoke-cpu", "smoke-cpu-interrupted"))
    if direct["step"] != 2 or resumed["step"] != direct["step"]:
        raise ValueError("La comparaison requiert exactement deux pas d'optimiseur dans chaque cas.")
    result = {f"{key}_identical": identical(direct[key], resumed[key]) for key in ("metadata", "weights", "optimizer")}
    result["losses_identical"] = [row["loss"] for row in direct["scores"]] == [row["loss"] for row in resumed["scores"]]
    if not all(result.values()):
        raise ValueError(f"La reprise diverge du témoin. {result}")
    save_json(root / "resume-check.json", {"steps": 2, **result})
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=RUNS)
    print(check(parser.parse_args().runs))
