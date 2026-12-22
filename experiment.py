"""Bit generation, descriptive statistics, and lossless exports."""

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib.metadata import version
from io import StringIO
from math import sqrt
from pathlib import Path
from random import Random
import secrets
from time import perf_counter

from qiskit import QuantumCircuit
from qiskit_aer import AerSimulator


QPU_DIR = Path(__file__).resolve().parent / "qpu"
SOURCES = ("random", "secrets", "aer")
MAX_BITS = 8192
MAX_REPEATS = 5
MAX_BASE_SEED = 2**31 - MAX_REPEATS


@dataclass(frozen=True)
class Run:
    source: str
    number: int
    bits: str
    created_utc: str
    elapsed_ms: float | None
    mode: str
    engine: str
    seed: int | None


@dataclass(frozen=True)
class Summary:
    zeros: int
    ones: int
    longest_streak: int
    lag1_correlation: float | None


def measurement_circuit(hadamard: bool) -> QuantumCircuit:
    circuit = QuantumCircuit(1, 1)
    if hadamard:
        circuit.h(0)
    circuit.measure(0, 0)
    return circuit


def generate_bits(source: str, count: int, seed: int | None, *, hadamard: bool = True) -> str:
    if not 1 <= count <= MAX_BITS:
        raise ValueError(f"count must be between 1 and {MAX_BITS}")
    if source == "random":
        if seed is None:
            raise ValueError("random requires a recorded seed")
        rng = Random(seed)
        return "".join(str(rng.getrandbits(1)) for _ in range(count))
    if source == "secrets":
        if seed is not None:
            raise ValueError("secrets does not accept a seed")
        return "".join(str(secrets.randbits(1)) for _ in range(count))
    if source == "aer":
        circuit = measurement_circuit(hadamard)
        simulator = AerSimulator(method="statevector")
        options = {"shots": count, "memory": True}
        if seed is not None:
            options["seed_simulator"] = seed
        memory = simulator.run(circuit, **options).result().get_memory(circuit)
        if len(memory) != count or any(bit not in ("0", "1") for bit in memory):
            raise RuntimeError("Aer returned unexpected per-shot memory")
        return "".join(memory)
    raise ValueError(f"unknown source: {source}")


def generate_comparison(
    count: int, repeats: int, *, hadamard: bool = True, base_seed: int | None = None,
) -> list[Run]:
    if not 32 <= count <= MAX_BITS:
        raise ValueError(f"count must be between 32 and {MAX_BITS}")
    if not 1 <= repeats <= MAX_REPEATS:
        raise ValueError(f"repeats must be between 1 and {MAX_REPEATS}")
    if base_seed is not None and not 0 <= base_seed <= MAX_BASE_SEED:
        raise ValueError(f"base_seed must be between 0 and {MAX_BASE_SEED}")

    runs = []
    random_seed_base = base_seed if base_seed is not None else secrets.randbelow(MAX_BASE_SEED + 1)
    for source in SOURCES:
        for number in range(1, repeats + 1):
            if source == "random":
                seed = random_seed_base + number - 1
                mode = "raw bits"
                engine = "Python random (Mersenne Twister)"
            elif source == "secrets":
                seed = None
                mode = "raw bits"
                engine = "Python secrets (system CSPRNG)"
            else:
                seed = base_seed + number - 1 if base_seed is not None else None
                mode = "H + measurement" if hadamard else "measurement only"
                engine = (
                    f"Qiskit {version('qiskit')} / AerSimulator "
                    f"{version('qiskit-aer')} (statevector)"
                )
            created_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
            started = perf_counter()
            bits = generate_bits(source, count, seed, hadamard=hadamard)
            elapsed_ms = (perf_counter() - started) * 1000
            runs.append(Run(source, number, bits, created_utc, elapsed_ms, mode, engine, seed))
    return runs


def hardware_runs(data: dict, hadamard: bool) -> list[Run]:
    """Use complete, ordered samples only. IBM reports time for the whole job."""
    mode = "H" if hadamard else "control"
    engine = f"IBM {data['backend']} q{data['qubit']} job={data['job_id']}"
    samples = [s for s in data["samples"] if s["mode"] == mode]
    count = data["shots"]
    repeats = data.get("repeats", 3)
    if not 32 <= count <= MAX_BITS or not 1 <= repeats <= MAX_REPEATS:
        raise ValueError("Unexpected IBM experiment size")
    if [s["run"] for s in samples] != list(range(1, repeats + 1)):
        raise ValueError("Incomplete IBM sample")
    runs = []
    for sample in samples:
        bits = sample["bits"]
        if not isinstance(bits, str) or len(bits) != count or set(bits) - {"0", "1"}:
            raise ValueError("Invalid IBM measurement data")
        runs.append(Run("ibm", sample["run"], bits, data["timestamps"]["finished"], None,
                        "H + measurement" if hadamard else "measurement only", engine, None))
    return runs


def summarize(bits: str) -> Summary:
    if not bits or any(bit not in "01" for bit in bits):
        raise ValueError("bits must be a nonempty binary string")
    ones = bits.count("1")
    longest = current = 1
    for previous, bit in zip(bits, bits[1:]):
        current = current + 1 if bit == previous else 1
        longest = max(longest, current)

    left = bits[:-1]
    right = bits[1:]
    pairs = len(left)
    left_ones = left.count("1")
    right_ones = right.count("1")
    both_ones = sum(a == b == "1" for a, b in zip(left, right))
    left_variance = pairs * left_ones - left_ones**2
    right_variance = pairs * right_ones - right_ones**2
    denominator = sqrt(left_variance * right_variance)
    correlation = (
        (pairs * both_ones - left_ones * right_ones) / denominator
        if denominator else None
    )
    return Summary(len(bits) - ones, ones, longest, correlation)


def export_txt(runs: list[Run]) -> str:
    sections = []
    for run in runs:
        elapsed = f"{run.elapsed_ms:.3f}" if run.elapsed_ms is not None else "N/A"
        metadata = (
            f"source={run.source} run={run.number} n={len(run.bits)} "
            f"mode={run.mode} seed={run.seed if run.seed is not None else 'N/A'} "
            f"created_utc={run.created_utc} elapsed_ms={elapsed} "
            f"engine={run.engine}"
        )
        sections.append(f"# {metadata}\n{run.bits}")
    return "\n\n".join(sections) + "\n"


def export_csv(runs: list[Run]) -> str:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(("source", "run", "shot", "bit", "n", "mode", "seed", "created_utc", "elapsed_ms", "engine"))
    for run in runs:
        for shot, bit in enumerate(run.bits, start=1):
            writer.writerow((
                run.source, run.number, shot, bit, len(run.bits), run.mode,
                run.seed if run.seed is not None else "", run.created_utc,
                f"{run.elapsed_ms:.3f}" if run.elapsed_ms is not None else "", run.engine,
            ))
    return output.getvalue()
