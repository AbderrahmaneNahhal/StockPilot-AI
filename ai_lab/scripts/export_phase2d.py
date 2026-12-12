"""Export the sealed Phase 2D run to reviewable tables, JSONL and figures."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile


METHODS = {
    "heuristic": ("Heuristique", "#946828"),
    "logistic": ("Logistique", "#176984"),
    "isotonic": ("Isotone", "#a13f62"),
}


def save_json(path, item):
    path.write_bytes((json.dumps(item, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8"))


def read(path):
    return json.loads(path.read_bytes())


def flatten(item, prefix=""):
    for field, value in item.items():
        name = prefix + field
        if isinstance(value, dict):
            yield from flatten(value, name + "_")
        else:
            yield name, value


def csv_table(path, rows):
    flat = [dict(flatten(row)) for row in rows]
    fields = list(dict.fromkeys(field for row in flat for field in row))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(flat)


def json_lines(path, rows):
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


def figures(run, destination):
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.grid": True, "grid.alpha": .2})
    max_risk = max((100 * point["risk"]["rate"] for curve in run["curves"].values()
                    for point in curve["points"] if point["risk"]["den"]), default=0.)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained", sharey=True)
    for gated, axis in zip((False, True), axes, strict=True):
        for method, (label, color) in METHODS.items():
            key = method + ("_gated" if gated else "")
            if key not in run["curves"]:
                continue
            points = [point for point in run["curves"][key]["points"] if point["risk"]["den"]]
            if points:
                x = [100 * point["coverage"]["rate"] for point in points]
                y = [100 * point["risk"]["rate"] for point in points]
                axis.step(x, y, where="pre", lw=2, color=color, label=label)
            if gated and key == run["selected"]:
                chosen = run["comparison"][key]
                if chosen["critical_risk"]["den"]:
                    axis.scatter(100 * chosen["coverage"]["rate"], 100 * chosen["critical_risk"]["rate"],
                                 marker="D", color=color, edgecolor="white", s=72, zorder=4, label="Seuil gelé")
        axis.set(title="Avec contraintes métier" if gated else "Scores seuls", xlabel="Couverture (%)",
                 xlim=(0, 100), ylim=(-1.5, max(65, max_risk + 4)))
        axis.legend(loc="upper left", frameon=False)
    axes[0].set_ylabel("Erreurs critiques parmi les acceptations (%)")
    fig.suptitle("Risque et couverture — test synthétique Phase 2D")
    fig.savefig(destination / "risque-couverture.png", dpi=160, facecolor="white")
    plt.close(fig)

    methods = [(method, tag) for method, tag in METHODS.items() if method in run["reliability"]]
    fig, axes = plt.subplots(1, len(methods), figsize=(3.8 * len(methods), 4.8), layout="constrained",
                            sharex=True, sharey=True, squeeze=False)
    for (method, (label, color)), axis in zip(methods, axes[0], strict=True):
        table = run["reliability"][method]
        occupied = [item for item in table["bins"] if item["observed"]["den"]]
        axis.plot([0, 1], [0, 1], color="#7c8791", lw=1, ls="--")
        axis.scatter([item["mean_score"] for item in occupied], [item["observed"]["rate"] for item in occupied],
                     s=[16 + 2 * item["observed"]["den"] for item in occupied],
                     color=color, alpha=.8, edgecolors="white", linewidths=.6)
        axis.set(title=f"{label} · ECE {table['ece']:.3f}", xlim=(-.03, 1.03), ylim=(-.03, 1.03), aspect="equal")
    axes[0, 0].set_ylabel("Proportion observée de commandes correctes")
    fig.suptitle("Fiabilité — 10 intervalles, taille des points selon l’effectif")
    fig.supxlabel("Score moyen de l’intervalle")
    fig.savefig(destination / "fiabilite.png", dpi=160, facecolor="white")
    plt.close(fig)
    return matplotlib.__version__


def export(root, work, destination):
    run = read(work / "test.json")
    seal = read(work / "seal.json")
    corpus = root / "ai_lab/datasets/synthetic/selective-orders-v1"
    protocol = root / "ai_lab/configs/phase_2d/protocol.json"
    for file, expected in ((work / "policy.json", seal["policy_sha256"]),
                           (corpus / "manifest.json", seal["corpus_manifest_sha256"]),
                           (protocol, seal["files"]["/work/ai_lab/configs/phase_2d/protocol.json"])):
        if sha256(file.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Empreinte de campagne différente pour {file.name}.")
    if not seal["sealed_utc"] < run["test_opened_utc"] <= run["test_completed_utc"]:
        raise ValueError("Chronologie de gel invalide.")
    destination.mkdir(parents=True, exist_ok=True)
    for file in (work / "policy.json", work / "seal.json", corpus / "manifest.json", protocol):
        copyfile(file, destination / file.name)
    json_lines(destination / "test-final.jsonl", run.pop("test_detailed"))
    json_lines(destination / "test-presegmente.jsonl", run.pop("segmented_detailed"))
    for key, name in (("baseline", "baseline"), ("comparison", "comparaison"), ("strata", "strates"),
                      ("errors", "analyse-erreurs"), ("intervals", "intervalles"),
                      ("curves", "risque-couverture"), ("reliability", "fiabilite")):
        save_json(destination / f"{name}.json", run[key])
    csv_table(destination / "comparaison.csv", [{"method": name, **row} for name, row in run["comparison"].items()])
    csv_table(destination / "strates.csv", run["strata"])
    csv_table(destination / "risque-couverture.csv", [{"method": name, **row} for name, curve in run["curves"].items()
                                                      for row in curve["points"]])
    csv_table(destination / "fiabilite.csv", [{"method": name, **row} for name, table in run["reliability"].items()
                                            for row in table["bins"]])
    plotting_version = figures(run, destination)
    execution = {key: run[key] for key in ("selected", "test_opened_utc", "test_completed_utc", "recipe_gate",
                                           "runtime_before", "runtime_after")}
    save_json(destination / "execution.json", {**execution, "matplotlib": plotting_version,
                                               "test_run_sha256": sha256((work / "test.json").read_bytes()).hexdigest()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.repository, args.work, args.output)
