"""Mesure reproductible d'un calcul FP32, avec référence CPU FP64."""

import argparse
import json
import math
import statistics
from time import perf_counter
import warnings

import torch


def measure(device, inputs, reference, repeats):
    left, right = (tensor.to(device) for tensor in inputs)
    on_gpu = device == "cuda"

    def synchronize():
        if on_gpu:
            torch.cuda.synchronize()

    def calculate():
        return (left @ right).relu()

    synchronize()
    baseline = None
    if on_gpu:
        torch.cuda.reset_peak_memory_stats()
        baseline = torch.cuda.memory_allocated()
    for _ in range(3):
        calculate()
    synchronize()
    timings = []
    max_error = 0.0
    for _ in range(repeats):
        start = perf_counter()
        output = calculate()
        synchronize()
        timings.append((perf_counter() - start) * 1000)
        actual = output.cpu()
        torch.testing.assert_close(actual, reference, atol=5e-5, rtol=2e-4)
        max_error = max(max_error, (actual - reference).abs().max().item())
        del output

    return {
        "median_ms": round(statistics.median(timings), 4),
        "p95_ms": round(sorted(timings)[math.ceil(.95 * len(timings)) - 1], 4),
        "max_absolute_error": max_error,
        "baseline_allocated_bytes": baseline,
        "peak_allocated_bytes": torch.cuda.max_memory_allocated() if on_gpu else None,
        "peak_reserved_bytes": torch.cuda.max_memory_reserved() if on_gpu else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("cpu", "gpu"), required=True)
    parser.add_argument("--repeats", type=int, default=30)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats doit être positif")

    torch.set_num_threads(4)
    torch.set_float32_matmul_precision("highest")
    generator = torch.Generator().manual_seed(2101)
    result = {
        "torch": torch.__version__,
        "cuda_runtime": torch.version.cuda,
        "cuda_available": torch.cuda.is_available(),
        "build_architectures": torch.cuda.get_arch_list(),
        "seed": 2101,
        "size": 1024,
        "cpu_threads": torch.get_num_threads(),
        "warmups": 3,
        "repeats": args.repeats,
    }
    if args.profile == "gpu" and result["cuda_available"]:
        properties = torch.cuda.get_device_properties(0)
        result["gpu"] = {
            "name": properties.name,
            "compute_capability": list(torch.cuda.get_device_capability(0)),
            "total_memory_bytes": properties.total_memory,
        }
    try:
        with torch.inference_mode():
            inputs = tuple(
                torch.randn(1024, 1024, generator=generator) / math.sqrt(1024)
                for _ in range(2)
            )
            reference = (inputs[0].double() @ inputs[1].double()).relu().float()
            result["cpu"] = measure("cpu", inputs, reference, args.repeats)
            if args.profile == "gpu":
                if not result["cuda_available"]:
                    raise RuntimeError("CUDA indisponible dans le profil GPU")
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    result["gpu"].update(measure("cuda", inputs, reference, args.repeats))
                result["warnings"] = [str(warning.message) for warning in caught]
    except (AssertionError, RuntimeError) as error:
        result["error"] = str(error)
    print(json.dumps(result, indent=2))
    return int("error" in result)


if __name__ == "__main__":
    raise SystemExit(main())
