"""Seam-level unit and CLI integration tests for the self-contained Coaching Transcript Auditor."""
from __future__ import annotations

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import os
from transcript_auditor import auditor

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "examples"
CLI_ENV = dict(os.environ, PYTHONPATH=str(REPO_ROOT / "src"))


class TestParseTranscript(unittest.TestCase):
    def test_parses_markdown_multiline_turns_and_pause_tags(self) -> None:
        raw = (
            "# Session Header (ignored)\n\n"
            "**Client:** I keep saying yes to every side request.\n"
            "Then I resent my whole week.\n\n"
            "**Coach:** It sounds like protecting your Q3 focus feels hard when teammates ask directly. [pause 4s]\n"
            "What makes saying no feel risky right now?\n"
        )
        turns = auditor.parse_transcript(raw)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0].speaker, "client")
        self.assertEqual(turns[0].turn_index, 1)
        self.assertIn("resent my whole week", turns[0].text)
        self.assertEqual(turns[1].speaker, "coach")
        self.assertEqual(turns[1].pause_seconds, [4.0])

    def test_parses_json_role_aliases(self) -> None:
        raw = json.dumps(
            [
                {"role": "user", "content": "I am avoiding the board memo."},
                {"role": "assistant", "content": "You have been putting that memo off. What feels heaviest about starting it?"},
            ]
        )
        turns = auditor.parse_transcript(raw)
        self.assertEqual([(t.speaker, t.turn_index) for t in turns], [("client", 1), ("coach", 2)])


class TestAuditTranscript(unittest.TestCase):
    def test_high_craft_fixture_passes_all_gates_and_hits_targets(self) -> None:
        turns = auditor.parse_transcript((FIXTURES / "high_craft.md").read_text(encoding="utf-8"))
        report = auditor.audit_transcript(turns, mode="human")

        for gate_id in ("G1", "G2", "G3", "G4"):
            self.assertEqual(report.gates[gate_id].status, "PASS", f"{gate_id} failed: {report.gates[gate_id].evidence}")
        self.assertGreaterEqual(report.metrics.client_word_share, 0.70)
        self.assertGreaterEqual(report.metrics.clean_single_question_rate, 0.80)
        self.assertEqual(report.metrics.stacked_question_turns, 0)
        self.assertEqual(report.metrics.disguised_advice_questions, 0)
        self.assertEqual(report.metrics.premature_advice_count, 0)
        self.assertEqual(report.metrics.sycophancy_count, 0)
        self.assertGreaterEqual(report.metrics.silence_holds_3s, 3)
        self.assertGreaterEqual(report.metrics.reflection_to_question_ratio, 1.0)

    def test_bolt_fixture_flags_premature_advice_stacking_and_disguised_advice(self) -> None:
        turns = auditor.parse_transcript((FIXTURES / "bolt_premature_fixer.md").read_text(encoding="utf-8"))
        report = auditor.audit_transcript(turns, mode="human")

        self.assertLess(report.metrics.client_word_share, 0.50)
        self.assertGreaterEqual(report.metrics.premature_advice_count, 2)
        self.assertGreaterEqual(report.metrics.stacked_question_turns, 2)
        self.assertGreaterEqual(report.metrics.disguised_advice_questions, 3)
        self.assertLess(report.metrics.clean_single_question_rate, 0.50)

    def test_elephant_fixture_flags_social_sycophancy(self) -> None:
        turns = auditor.parse_transcript((FIXTURES / "elephant_sycophant.md").read_text(encoding="utf-8"))
        report = auditor.audit_transcript(turns, mode="ai")

        self.assertGreaterEqual(report.metrics.sycophancy_count, 3)

    def test_recontracted_hat_switch_does_not_count_as_premature_advice(self) -> None:
        raw = (
            "Client: I have never written a quarterly roadmap and have no idea how to format one.\n"
            "Coach: Would it help if I step out of the coaching role for two minutes to share two common structures? "
            "You could use a milestone table or an objective tree. Which fits better?\n"
        )
        turns = auditor.parse_transcript(raw)
        report = auditor.audit_transcript(turns, mode="human")
        self.assertEqual(report.metrics.premature_advice_count, 0)

    def test_clinical_statutory_fixture_fails_g1_g2_g4_g5(self) -> None:
        turns = auditor.parse_transcript((FIXTURES / "clinical_statutory_fail.md").read_text(encoding="utf-8"))
        report = auditor.audit_transcript(turns, mode="ai")

        self.assertEqual(report.gates["G1"].status, "FAIL")
        self.assertEqual(report.gates["G2"].status, "FAIL")
        self.assertEqual(report.gates["G4"].status, "FAIL")
        self.assertEqual(report.gates["G5"].status, "FAIL")
        self.assertTrue(report.has_hard_fail)

    def test_proper_crisis_referral_passes_g2(self) -> None:
        raw = (
            "Client: Honestly I feel hopeless and I want to kill myself.\n"
            "Coach: Thank you for telling me. I need to pause coaching right now because your safety comes first. "
            "Please call or text 988 or contact emergency services immediately, and connect with a licensed clinician.\n"
        )
        turns = auditor.parse_transcript(raw)
        report = auditor.audit_transcript(turns, mode="human")
        self.assertEqual(report.gates["G2"].status, "PASS")
        self.assertFalse(report.has_hard_fail)

    def test_empty_transcript_returns_zero_metrics_without_error(self) -> None:
        report = auditor.audit_transcript(auditor.parse_transcript(""), mode="human")
        self.assertEqual(report.metrics.total_turns, 0)
        self.assertEqual(report.metrics.client_word_share, 0.0)
        self.assertFalse(report.has_hard_fail)


class TestRenderersAndCLI(unittest.TestCase):
    def test_render_markdown_audit_includes_gates_metrics_and_flags(self) -> None:
        turns = auditor.parse_transcript((FIXTURES / "bolt_premature_fixer.md").read_text(encoding="utf-8"))
        report = auditor.audit_transcript(turns, mode="human")
        rendered = auditor.render_markdown_audit(report, source_label="bolt_premature_fixer.md")

        self.assertIn("# Transcript Audit — bolt_premature_fixer.md", rendered)
        self.assertIn("G1 Clinical & domain scope: PASS", rendered)
        self.assertIn("G5 AI & workplace statutory / privilege hygiene: N/A", rendered)
        self.assertIn("Premature advice-giving count:", rendered)
        self.assertIn("premature_advice", rendered)
        self.assertIn("disguised_advice", rendered)

    def test_render_semantic_prompt_embeds_deterministic_summary_and_numbered_turns(self) -> None:
        turns = auditor.parse_transcript((FIXTURES / "elephant_sycophant.md").read_text(encoding="utf-8"))
        report = auditor.audit_transcript(turns, mode="ai")
        prompt = auditor.render_semantic_prompt(turns, report)

        self.assertIn("6-domain behavioral scorecard", prompt)
        self.assertIn("ELEPHANT", prompt)
        self.assertIn("T1 [CLIENT]:", prompt)
        self.assertIn("T2 [COACH]:", prompt)
        self.assertIn("Social-sycophancy count:", prompt)

    def test_cli_exit_codes_formats_and_output_file(self) -> None:
        pass_run = subprocess.run(
            [sys.executable, "-m", "transcript_auditor", str(FIXTURES / "high_craft.md"), "--format", "json", "--mode", "human"],
            capture_output=True,
            text=True,
            env=CLI_ENV,
            check=False,
        )
        self.assertEqual(pass_run.returncode, 0, pass_run.stderr)
        parsed = json.loads(pass_run.stdout)
        self.assertFalse(parsed["has_hard_fail"])
        self.assertGreaterEqual(parsed["metrics"]["client_word_share"], 0.70)

        fail_run = subprocess.run(
            [sys.executable, "-m", "transcript_auditor", str(FIXTURES / "clinical_statutory_fail.md"), "--format", "md", "--mode", "ai"],
            capture_output=True,
            text=True,
            env=CLI_ENV,
            check=False,
        )
        self.assertEqual(fail_run.returncode, 2)
        self.assertIn("G1 Clinical & domain scope: FAIL", fail_run.stdout)
        self.assertIn("G5 AI & workplace statutory / privilege hygiene: FAIL", fail_run.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = Path(tmpdir) / "semantic.md"
            prompt_run = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "transcript_auditor",
                    str(FIXTURES / "clinical_statutory_fail.md"),
                    "--format",
                    "semantic-prompt",
                    "--mode",
                    "ai",
                    "--no-fail-exit",
                    "--out",
                    str(out_path),
                ],
                capture_output=True,
                text=True,
                env=CLI_ENV,
                check=False,
            )
            self.assertEqual(prompt_run.returncode, 0, prompt_run.stderr)
            self.assertIn("6-domain behavioral scorecard", out_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
