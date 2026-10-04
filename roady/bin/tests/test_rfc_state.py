"""Moving an RFC along the flow: ``rfc state``.

The flow is the schema's, so the table every pair is read against here
is the fixture schema's own ``flow: moves:``. The RFCs are written so
that no rule but the flow can refuse a move — an answer, and the human's
accept — except where a test is about the rules.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rfc_store import ANSWER, SCHEMA, Store, reviewer  # noqa: E402
from roady_lib.rfc.loading import load_rfc_schema  # noqa: E402

FLOW = load_rfc_schema(SCHEMA.parent).flow
STATES = tuple(FLOW)

# Valid in every state, so the flow is the only thing a move can break.
SETTLED = {"answer": ANSWER, "reviewers": [reviewer(verdict="accept")]}


def meta(store: Store, name: str) -> str:
    return (store.rfcs / name / "00-meta.yml").read_text(encoding="utf-8")


class EveryPairTest(unittest.TestCase):
    """All 49 pairs: listed ones move, the rest are refused."""

    def test_every_listed_move_is_made_and_every_other_refused(self):
        for start in STATES:
            store = Store(self, git=True)
            names = {}
            for number, target in enumerate(STATES, start=1):
                rfc_id = f"RFC{number:03d}"
                store.rfc(rfc_id, slug=target, state=start, **SETTLED)
                names[target] = (rfc_id, f"{rfc_id}-{target}")
            store.commit(f"seven RFCs in {start}")
            for target in STATES:
                rfc_id, name = names[target]
                allowed = target == start or target in FLOW[start]
                with self.subTest(move=f"{start} -> {target}"):
                    before = meta(store, name)
                    head = store.git("rev-parse", "HEAD")

                    code, _, errors = store.run("rfc", "state", rfc_id,
                                                target)

                    if allowed:
                        self.assertEqual(0, code, errors)
                        self.assertIn(f"state: {target}\n",
                                      meta(store, name))
                    else:
                        self.assertEqual(2, code, errors)
                        self.assertEqual(before, meta(store, name))
                        self.assertEqual(head,
                                         store.git("rev-parse", "HEAD"))


class TheMaintainersFlowTest(unittest.TestCase):

    def test_the_fixture_declares_the_maintainers_flow(self):
        """The table the pairs above are read against, written out."""
        self.assertEqual({
            "draft": ("proposed", "stale", "withdrawn"),
            "stale": ("draft", "withdrawn"),
            "proposed": ("accepted", "rejected", "draft", "withdrawn"),
            "accepted": ("superseded",),
            "rejected": (),
            "superseded": (),
            "withdrawn": (),
        }, dict(FLOW))

    def move(self, start: str, target: str) -> tuple[int, str, str]:
        store = Store(self, git=True)
        store.rfc("RFC001", state=start, **SETTLED)
        store.commit("one RFC")
        return store.run("rfc", "state", "RFC001", target)

    def test_proposed_to_stale_is_refused(self):
        code, _, errors = self.move("proposed", "stale")

        self.assertEqual(2, code)
        self.assertIn("RFC001 is proposed; the flow does not move it to "
                      "stale", errors)

    def test_stale_to_proposed_is_refused(self):
        code, _, errors = self.move("stale", "proposed")

        self.assertEqual(2, code)
        self.assertIn("from stale it moves to draft, withdrawn", errors)

    def test_stale_to_draft_is_made(self):
        code, output, errors = self.move("stale", "draft")

        self.assertEqual(0, code, errors)
        self.assertIn("RFC001: stale -> draft", output)

    def test_a_final_state_says_it_is_final(self):
        code, _, errors = self.move("withdrawn", "draft")

        self.assertEqual(2, code)
        self.assertIn("from withdrawn it moves to nothing; it is final",
                      errors)

    def test_a_state_outside_the_set_is_refused(self):
        code, _, errors = self.move("draft", "open")

        self.assertEqual(2, code)
        self.assertIn("'open' is not an RFC state", errors)


class TheRulesRefuseTooTest(unittest.TestCase):

    def test_accepting_without_an_answer_is_refused_and_named(self):
        store = Store(self, git=True)
        store.rfc("RFC001", state="proposed",
                  reviewers=[reviewer(verdict="accept")])
        store.commit("one RFC")
        before = meta(store, "RFC001-a-question")

        code, output, errors = store.run("rfc", "state", "RFC001",
                                         "accepted")

        self.assertEqual(2, code)
        self.assertEqual("", output)
        self.assertIn("RFC001 would be accepted with 1 error; it stays "
                      "proposed\n  accepted without an answer", errors)
        self.assertEqual(before, meta(store, "RFC001-a-question"))

    def test_accepting_with_a_required_pending_reviewer_is_refused(self):
        store = Store(self, git=True)
        store.rfc("RFC001", state="proposed", answer=ANSWER)
        store.commit("one RFC")

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(2, code)
        self.assertIn("accepted while the required reviewer maintainer "
                      "(human) says pending", errors)


class ReviewRoundOneTest(unittest.TestCase):
    """What the first review found the moves did not prove."""

    def proposed(self, **changed) -> Store:
        store = Store(self, git=True)
        store.rfc("RFC001", state="proposed", **changed)
        store.commit("one RFC")
        return store

    def test_an_answer_of_empty_parts_refuses_accepting(self):
        store = self.proposed(
            answer={"chosen": None, "rationale": None, "date": None},
            reviewers=[reviewer(verdict="accept")])
        head = store.git("rev-parse", "HEAD")

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(2, code)
        self.assertIn("accepted with an empty answer.chosen", errors)
        self.assertEqual(head, store.git("rev-parse", "HEAD"))

    def test_an_answer_naming_no_option_refuses_accepting(self):
        store = self.proposed(answer={**ANSWER, "chosen": "Z"},
                              reviewers=[reviewer(verdict="accept")])

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(2, code)
        self.assertIn("answer.chosen names option 'Z'", errors)

    def test_a_required_agent_still_pending_refuses_accepting(self):
        store = self.proposed(
            answer=ANSWER,
            reviewers=[reviewer(verdict="accept"),
                       reviewer("engineering", "agent", "required",
                                "pending")])

        code, _, errors = store.run("rfc", "state", "RFC001", "accepted")

        self.assertEqual(2, code)
        self.assertIn("accepted while the required reviewer engineering "
                      "(agent) says pending", errors)

    def test_another_rfcs_error_does_not_refuse_this_move(self):
        store = Store(self, git=True)
        store.rfc("RFC001", state="draft")
        store.rfc("RFC002", slug="broken", blocks=["F999"])
        store.commit("one sound RFC, one broken")

        code, output, errors = store.run("rfc", "state", "RFC001",
                                         "proposed")

        self.assertEqual(0, code, errors)
        self.assertIn("RFC001: draft -> proposed", output)

    def test_another_rfcs_staged_and_dirty_files_stay_out(self):
        store = Store(self, git=True)
        store.rfc("RFC001", state="draft")
        other = store.rfc("RFC002", slug="other", state="draft")
        store.commit("two RFCs")
        (other / "10-body.md").write_text("# Staged\n", encoding="utf-8")
        store.git("add", "--", str(other / "10-body.md"))
        (other / "00-meta.yml").write_text(
            (other / "00-meta.yml").read_text(encoding="utf-8")
            + "# dirty\n", encoding="utf-8")

        code, _, errors = store.run("rfc", "state", "RFC001", "proposed")

        self.assertEqual(0, code, errors)
        self.assertEqual(["rfcs/RFC001-a-question/00-meta.yml"],
                         store.git("show", "--name-only", "--format=",
                                   "HEAD").splitlines())
        self.assertEqual("rfcs/RFC002-other/10-body.md",
                         store.git("diff", "--cached", "--name-only"))
        self.assertEqual("rfcs/RFC002-other/00-meta.yml",
                         store.git("diff", "--name-only"))


class TheWriteTest(unittest.TestCase):

    def setUp(self):
        self.store = Store(self, git=True)
        self.store.rfc("RFC001", state="draft")
        self.store.rfc("RFC002", slug="other", state="draft")
        self.store.commit("two RFCs")
        other = self.store.rfcs / "RFC002-other" / "10-body.md"
        other.write_text("# Somebody else's edit\n", encoding="utf-8")
        self.before = meta(self.store, "RFC001-a-question")

    def test_a_move_rewrites_the_state_line_and_nothing_else(self):
        self.store.run("rfc", "state", "RFC001", "proposed")

        after = meta(self.store, "RFC001-a-question")
        self.assertEqual(self.before.replace("state: draft\n",
                                             "state: proposed\n"), after)
        self.assertNotEqual(self.before, after)

    def test_a_move_commits_the_rfcs_directory_alone(self):
        code, output, errors = self.store.run("rfc", "state", "RFC001",
                                              "proposed")

        self.assertEqual(0, code, errors)
        committed = self.store.git("show", "--name-only", "--format=",
                                   "HEAD").splitlines()
        self.assertEqual(["rfcs/RFC001-a-question/00-meta.yml"], committed)
        self.assertEqual("M rfcs/RFC002-other/10-body.md",
                         self.store.git("status", "--porcelain"))
        self.assertIn("RFC001: draft -> proposed\n", output)
        self.assertIn("  carried 00-meta.yml\n  left nothing\n", output)
        self.assertEqual("chore(roadmap): proposed RFC001",
                         self.store.git("log", "-1", "--format=%s"))

    def test_the_state_it_has_commits_its_edits(self):
        body = self.store.rfcs / "RFC001-a-question" / "10-body.md"
        body.write_text("# Background\n\nWritten.\n", encoding="utf-8")

        code, output, errors = self.store.run("rfc", "state", "RFC001",
                                              "draft")

        self.assertEqual(0, code, errors)
        self.assertIn("RFC001: draft\n", output)
        self.assertIn("  carried 10-body.md\n", output)

    def test_the_state_it_has_with_no_edit_commits_nothing(self):
        head = self.store.git("rev-parse", "HEAD")

        code, output, _ = self.store.run("rfc", "state", "RFC001", "draft")

        self.assertEqual(0, code)
        self.assertIn("nothing to commit; RFC001 is already draft and its "
                      "files are unchanged", output)
        self.assertEqual(head, self.store.git("rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()
