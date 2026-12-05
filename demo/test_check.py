from contextlib import redirect_stdout
from io import StringIO
import unittest

from demo.check import CheckFailed, Demo, run
from demo.mocks import mock_server


class DemoCheckTests(unittest.TestCase):
    def check_scenario(self, status, *messages, seed_only=False, **mock_options):
        with mock_server(**mock_options) as base:
            demo = Demo(base, base, map_timeout=1, consult_timeout=1)
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(run(demo, seed_only=seed_only), status, output.getvalue())
            for message in messages:
                self.assertIn(message, output.getvalue())
            state = demo.state()
            self.assertEqual(len(state["records"]), 4 if seed_only and status == 0 else 0)
            self.assertEqual(state["alert"]["level"], "watch" if seed_only and status == 0 else "quiet")

    def test_full_demo_with_fallback_seed(self):
        self.check_scenario(0, "HTTP 405; used POST /records", "distinct draft", "offline case fired 5/5 alert")

    def test_full_demo_uses_stage_village_when_seed_lists_multiple_villages(self):
        self.check_scenario(0, "Bandalo, Méliandou", "offline case fired 5/5 alert",
                            seed_status=200, seed_villages=("Bandalo", "Méliandou"))

    def test_stage_seed_uses_endpoint_and_leaves_watch_cluster(self):
        self.check_scenario(0, "POST /demo/seed; 4/5", seed_only=True, seed_status=200)

    def test_seed_server_error_does_not_fallback(self):
        self.check_scenario(1, "🔴 Seed one case short", seed_status=503)

    def test_missing_draft_fails_even_when_alert_fires(self):
        self.check_scenario(1, "🔴 Confirm transcript_draft", "🟢 Confirm alert fired", include_draft=False)

    def test_missing_alert_fails_even_when_draft_is_present(self):
        self.check_scenario(1, "🟢 Confirm transcript_draft", "🔴 Confirm alert fired", fire_alert=False)

    def test_missing_record_has_bounded_map_wait(self):
        with mock_server() as base:
            demo = Demo(base, base, map_timeout=0.05, consult_timeout=1)
            with self.assertRaisesRegex(CheckFailed, "not in /state within 0.05s"):
                demo.wait_for_record("not-present")
