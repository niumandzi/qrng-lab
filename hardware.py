"""Submit one Open Plan experiment or retrieve a previously submitted job."""

import argparse
import json
from time import sleep
from pathlib import Path

from dotenv import dotenv_values
from qiskit.transpiler import generate_preset_pass_manager
from qiskit_ibm_runtime import QiskitRuntimeService, SamplerV2

from experiment import MAX_BITS, MAX_REPEATS, QPU_DIR, measurement_circuit

ROOT = Path(__file__).resolve().parent
SHOTS = 1024
REPEATS = 3
MAX_SECONDS = 10
MODES = ("H", "control")


def circuits(backend, qubit, modes):
    pm = generate_preset_pass_manager(
        backend=backend, optimization_level=1, initial_layout=[qubit]
    )
    return [pm.run(measurement_circuit(mode == "H")) for mode in modes]


def ordered_samples(result, shots=SHOTS, repeats=REPEATS, modes=MODES):
    if len(result) != len(modes) * repeats:
        raise ValueError("Incomplete IBM Sampler result")
    samples = []
    for index, pub in enumerate(result):
        memory = pub.data.c.get_bitstrings()
        if len(memory) != shots or any(bit not in ("0", "1") for bit in memory):
            raise ValueError("Invalid single-qubit shot data")
        samples.append(dict(mode=modes[index // repeats], run=index % repeats + 1,
                            bits="".join(memory)))
    return samples


def estimated_seconds(shots, repeats):
    # IBM's rough estimate for a single sub-job without error mitigation.
    return 2 + 0.00035 * shots * repeats


def submit(service, shots=SHOTS, repeats=REPEATS, modes=MODES):
    if (not 32 <= shots <= MAX_BITS or not 1 <= repeats <= MAX_REPEATS
            or modes not in (MODES, ("H",), ("control",))
            or estimated_seconds(shots, repeats * len(modes)) > MAX_SECONDS):
        raise ValueError("Invalid experiment or estimate above the QPU time limit")
    if any(QPU_DIR.glob("*.pending")):
        raise RuntimeError("Resume the pending job first")
    if not any(i["crn"] == service.active_instance() and i["plan"] == "open"
               for i in service.instances()):
        raise RuntimeError("An IBM Open Plan instance is required")
    if service.usage()["usage_remaining_seconds"] < MAX_SECONDS:
        raise RuntimeError("Insufficient Open Plan time")
    backend = service.least_busy(simulator=False, operational=True)
    props = backend.properties()
    qubit = min((q for q in range(backend.num_qubits) if props.is_qubit_operational(q)),
                key=props.readout_error)
    pubs = [qc for qc in circuits(backend, qubit, modes) for _ in range(repeats)]
    sampler = SamplerV2(mode=backend, options={"max_execution_time": MAX_SECONDS})
    QPU_DIR.mkdir(exist_ok=True)
    job = sampler.run(pubs, shots=shots)
    print(f"{backend.name} q{qubit} job {job.job_id()}", flush=True)
    record = dict(job_id=job.job_id(), backend=backend.name, qubit=qubit, shots=shots,
                  repeats=repeats, modes=modes)
    with (QPU_DIR / f"{job.job_id()}.pending").open("x") as f:
        json.dump(record, f)
    return job, record


def collect(job, record):
    try:
        result = job.result(timeout=120)
    except Exception:
        if job.status() in ("CANCELLED", "ERROR"):
            (QPU_DIR / f"{job.job_id()}.pending").unlink(missing_ok=True)
        raise
    samples = ordered_samples(result, record["shots"], record.get("repeats", REPEATS),
                              record.get("modes", MODES))
    # IBM can initially report zero while usage accounting is still pending.
    metrics = job.metrics()
    for _ in range(6):
        if metrics["usage"].get("quantum_seconds"):
            break
        sleep(3)
        metrics = job.metrics()
    record.update(samples=samples, timestamps=metrics["timestamps"],
                  quantum_seconds=metrics["usage"].get("quantum_seconds") or None)
    path = QPU_DIR / f"{job.job_id()}.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(record, indent=2) + "\n")
    temp.replace(path)
    path.with_suffix(".pending").unlink(missing_ok=True)
    print(path, record["quantum_seconds"], "QPU seconds")
    return record


def connect():
    env = dotenv_values(ROOT / ".env", interpolate=False)
    if not env.get("QISKIT_IBM_TOKEN") or not env.get("QISKIT_IBM_INSTANCE"):
        raise ValueError("Set QISKIT_IBM_TOKEN and QISKIT_IBM_INSTANCE in .env")
    return QiskitRuntimeService(
        channel="ibm_quantum_platform", token=env["QISKIT_IBM_TOKEN"],
        instance=env["QISKIT_IBM_INSTANCE"],
    )


def resume(service, job_id):
    if not job_id.isalnum():
        raise ValueError("Invalid job ID")
    record = json.loads((QPU_DIR / f"{job_id}.pending").read_text())
    return service.job(job_id), record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--submit", action="store_true", help="Spend Open Plan time on one job")
    action.add_argument("--resume", metavar="JOB_ID", help="Fetch a pending job without submitting")
    args = parser.parse_args()
    service = connect()
    if args.submit:
        job, record = submit(service)
    else:
        job, record = resume(service, args.resume)
    collect(job, record)


if __name__ == "__main__":
    main()
