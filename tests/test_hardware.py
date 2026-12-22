import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from qiskit.primitives.containers import BitArray, DataBin, SamplerPubResult
from qiskit_ibm_runtime.fake_provider import FakeManilaV2
from streamlit.testing.v1 import AppTest

import hardware


class HardwareTests(unittest.TestCase):
    def test_one_job_same_qubit_and_offline_demo(self):
        with TemporaryDirectory() as temp, patch.object(hardware, "QPU_DIR", Path(temp)), \
                patch("hardware.SamplerV2") as sampler, patch("hardware.QiskitRuntimeService") as service:
            service.instances.return_value = [{"crn": "test", "plan": "open"}]
            service.active_instance.return_value = "test"
            service.usage.return_value = {"usage_remaining_seconds": 600}
            service.least_busy.return_value = FakeManilaV2()
            job = sampler.return_value.run.return_value
            job.job_id.return_value = "example"
            job.metrics.side_effect = [
                {"usage": {"quantum_seconds": 0}},
                {"timestamps": {"finished": "test"}, "usage": {"quantum_seconds": 3}},
            ]
            memory = ["1", "0"] * 512
            job.result.return_value = [
                SamplerPubResult(DataBin(c=BitArray.from_samples(bits)))
                for bits in [memory] * 3 + [["0"] * 1024] * 3
            ]
            with patch('hardware.sleep'):
                hardware.collect(*hardware.submit(service))
            sampler.return_value.run.assert_called_once()
            call = sampler.return_value.run.call_args
            self.assertEqual(call.kwargs["shots"], 1024)
            self.assertEqual(len(call.args[0]), 6)
            data = json.loads((Path(temp) / "example.json").read_text())
            self.assertEqual(data["quantum_seconds"], 3)
            self.assertEqual(data["samples"][0]["bits"], "10" * 512)
            for qc in call.args[0]:
                self.assertEqual(qc.find_bit(qc.data[-1].qubits[0]).index, data["qubit"])
    def test_start_submits_once_per_click_and_preserves_previous_comparison(self):
        with TemporaryDirectory() as temp, patch.object(hardware, "QPU_DIR", Path(temp)), \
                patch("experiment.QPU_DIR", Path(temp)), patch("hardware.SamplerV2") as sampler, \
                patch("hardware.connect") as connect:
            service = connect.return_value
            service.instances.return_value = [{"crn": "test", "plan": "open"}]
            service.active_instance.return_value = "test"
            service.usage.return_value = {"usage_remaining_seconds": 600}
            service.least_busy.return_value = FakeManilaV2()
            submit = sampler.return_value.run
            job = submit.return_value
            job.job_id.return_value = "first"
            job.metrics.return_value = {"timestamps": {"finished": "test"}, "usage": {"quantum_seconds": 2}}
            job.result.return_value = [SamplerPubResult(DataBin(c=BitArray.from_samples(["1","0"]*16)))]
            app_path = Path(__file__).resolve().parents[1] / "app.py"
            app = AppTest.from_file(str(app_path), default_timeout=60).run()
            app.number_input(key="sample_size").set_value(32)
            app.number_input(key="repeats").set_value(1).run()
            connect.assert_not_called()
            app.button(key="generate").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.metric[3].value, "50,00%")
            first = app.session_state["result"][0]
            self.assertEqual([r.source for r in first], ["random", "secrets", "aer", "ibm"])
            self.assertTrue(all(len(r.bits)==32 for r in first))
            app.toggle(key="demo_hadamard").set_value(False)
            app.number_input(key="sample_size").set_value(64)
            app.number_input(key="repeats").set_value(2).run()
            self.assertEqual(first, app.session_state["result"][0])
            self.assertEqual(submit.call_count, 1)
            job.job_id.return_value = "second"
            job.result.side_effect = [TimeoutError(), [SamplerPubResult(
                DataBin(c=BitArray.from_samples(["0"]*64))) for _ in range(2)]]
            service.job.return_value = job
            app.button(key="generate").click().run()
            self.assertTrue(app.error)
            self.assertEqual(first, app.session_state["result"][0])
            self.assertEqual(app.button(key="generate").label, "Получить результат IBM")
            app.button(key="generate").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            second = app.session_state["result"][0]
            self.assertEqual(len(second), 8)
            self.assertTrue(all(len(r.bits)==64 for r in second))
            self.assertEqual(app.metric[2].value, "0,00%")
            self.assertEqual(app.metric[3].value, "0,00%")
            self.assertEqual(len(app.dataframe[0].value), 4)
            self.assertEqual(len(app.dataframe[1].value), 8)
            self.assertEqual(submit.call_count, 2)
            self.assertEqual(submit.call_args.kwargs["shots"], 64)
            self.assertEqual(len(submit.call_args.args[0]), 2)
            self.assertEqual(set(submit.call_args.args[0][0].count_ops()), {"measure"})
            service.job.assert_called_once_with("second")
            app.number_input(key="sample_size").set_value(8192)
            app.number_input(key="repeats").set_value(5).run()
            self.assertTrue(app.button(key="generate").disabled)

    def test_invalid_result_is_rejected(self):
        with self.assertRaises(ValueError):
            hardware.ordered_samples([])
