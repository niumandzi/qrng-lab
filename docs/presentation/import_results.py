"""Import the experiment report. Run from the project root with the app's Python."""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from experiment import generate_bits  # noqa: E402


def import_report(markdown):
    sections = {}
    for header, body in re.findall(r"<summary>(.*?)</summary>(.*?)</details>", markdown, re.S):
        name = header.split("·")[0].strip()
        blocks = re.findall(r"```text\s*([01\s]+)```", body)
        runs = ["".join(b.split()) for b in blocks]
        if name in sections or len(runs) != 3 or any(len(b) != 1024 for b in runs):
            raise ValueError(f"Expected three distinct 1024-bit blocks for {name}")
        sections[name] = runs

    def field(pattern):
        found = re.search(pattern, markdown)
        if not found:
            raise ValueError(f"Missing field in report: {pattern}")
        return found[1]

    device = field(r"`(ibm_\w+)`")
    qubit = int(field(r"физический кубит №\s*(\d+)"))
    job = field(r"Задача IBM `([a-z0-9]+)` завершилась со статусом `DONE`")
    seeds = [73, 74, 75]
    data = {
        "random": {"name": "Python random", "runs": sections["Python random"], "seeds": seeds},
        "secrets": {"name": "Python secrets", "runs": sections["Python secrets"]},
        "aer": {"name": "Qiskit Aer", "runs": sections["Aer, с H"],
                "control": sections["Aer, без H"], "seeds": seeds},
        "ibm": {"name": "IBM Quantum", "backend": device, "qubit": qubit, "job": job,
                "runs": sections["IBM, с H"], "control": sections["IBM, без H"]},
    }
    # Repeating with a fixed seed is a separate experiment from changing it.
    for key in ("random", "aer"):
        series = data[key]
        fresh = [generate_bits(key, 1024, seed) for seed in seeds]
        if fresh != series["runs"]:
            raise ValueError(f"{key} does not match the seeds and simulator in this report")
        series["repeat"] = fresh[0]
    if any("1" in bits for bits in data["aer"]["control"]):
        raise ValueError("This presentation assumes a noiseless Aer control")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=HERE / "results.json")
    args = parser.parse_args()
    data = import_report(args.report.read_text(encoding="utf-8"))
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
