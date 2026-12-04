import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


class AppSmokeTests(unittest.TestCase):
    def test_generate_comparison_shows_all_four_blocks(self):
        app_path = Path(__file__).resolve().parents[1] / "app.py"
        app = AppTest.from_file(str(app_path), default_timeout=60).run()
        self.assertFalse(app.exception)
        app.number_input(key="sample_size").set_value(32).run()
        app.button(key="generate").click().run(timeout=60)
        self.assertFalse(app.exception)
        self.assertEqual([heading.value for heading in app.subheader if heading.value[0].isdigit()], [
            "1. Схема и контроль", "2. Битовая мозаика",
            "3. Баланс и соседние биты", "4. Время и разброс запусков",
        ])
        self.assertEqual(app.metric[1].value, "0%")
        self.assertTrue(any("Измерено в Aer" in caption.value for caption in app.caption))
        self.assertEqual(app.selectbox(key="mosaic_source").value, "aer")
        app.selectbox(key="mosaic_source").select("random").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="mosaic_source").value, "random")

        app.toggle[0].set_value(True)
        app.button(key="generate").click().run(timeout=60)
        self.assertFalse(app.exception)
        self.assertEqual([metric.value for metric in app.metric], ["50%", "0.0%"])
        self.assertIn("Измерено в Aer · 0 из 96 бит по всем прогонам.", [
            caption.value for caption in app.caption
        ])


if __name__ == "__main__":
    unittest.main()
