import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


class AppSmokeTests(unittest.TestCase):
    def test_local_comparison_waits_for_start(self):
        app = AppTest.from_file(str(APP), default_timeout=60)
        app.query_params["demo"] = "0"
        app.run()
        app.number_input(key="sample_size").set_value(32).run()
        self.assertFalse(app.metric)
        app.button(key="generate").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 9)
        self.assertEqual(len(app.get("image")), 3)
        app.toggle(key="demo_hadamard").set_value(False).run()
        self.assertTrue(app.session_state["result"][3])
        app.button(key="generate").click().run()
        self.assertEqual(app.metric[2].value, "0,00%")
        self.assertEqual(len(app.dataframe[0].value), 3)
        self.assertEqual(app.dataframe[1].value["Единицы"].tolist()[-3:], [0, 0, 0])

    def test_replay_does_not_send_jobs(self):
        with TemporaryDirectory() as temp, patch("experiment.QPU_DIR", Path(temp)), \
                patch("hardware.connect") as connect:
            record = dict(backend="test", qubit=1, job_id="sample", shots=32, repeats=1,
                          timestamps={"finished": "test"}, samples=[
                              dict(mode="H", run=1, bits="10"*16),
                              dict(mode="control", run=1, bits="0"*32),
                          ])
            (Path(temp) / "sample.json").write_text(json.dumps(record))
            app = AppTest.from_file(str(APP), default_timeout=60).run()
            app.segmented_control(key="mode").set_value("Запись IBM").run()
            app.button(key="generate").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[5].value, "50,00%")
            app.toggle(key="demo_hadamard").set_value(False).run()
            self.assertEqual(app.metric[5].value, "50,00%")
            app.button(key="generate").click().run()
            self.assertEqual(app.metric[5].value, "0,00%")
            self.assertTrue(any("тоже получились только нули" in m.value for m in app.markdown))
            record["samples"][1]["bits"] = "1" + "0" * 31
            (Path(temp) / "sample.json").write_text(json.dumps(record))
            app.button(key="generate").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("**1 из 32**" in m.value for m in app.markdown))
            self.assertFalse(any("тоже получились только нули" in m.value for m in app.markdown))
            connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
