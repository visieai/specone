"""LANE-KEEPS-PROOF: a lane switch keeps the red and green runs."""

from __future__ import annotations

import unittest
from typing import Any

from tests.flow_support import write_state
from tests.test_workflow import SPEC, WorkflowCase, entry, path_to, run


def switched_history(note: str) -> list[dict[str, Any]]:
    """A quick-lane path to implementing, then back to approved and in again.

    Args:
        note: The note of the move back to approved (`lane switch` for a switch).

    Returns:
        The history entries.
    """
    history = path_to("implementing")
    back = {**entry("implementing", "approved"), "note": note, "rework": True}
    return [*history, back, entry("approved", "planned"), entry("planned", "implementing")]


class LaneKeepsProofAC01Test(WorkflowCase):
    """LANE-KEEPS-PROOF-AC01: red and green survive a switch to the full lane."""

    def leave(self, note: str) -> dict[str, Any]:
        """Records red then green before the move back, then leaves implementing.

        Args:
            note: The note of the move back to approved.

        Returns:
            The `specone.move/1` payload.
        """
        before = len(path_to("implementing"))
        runs = [
            run("red", matched=True, move_index=before),
            run("green", matched=True, move_index=before),
        ]
        root = self.project()
        write_state(
            root,
            SPEC,
            state="implementing",
            lane="full",
            history=switched_history(note),
            runs=runs,
        )
        _code, payload = self.cli(root, "state", "set", SPEC, "reviewing")
        return payload

    def refusal_codes(self, payload: dict[str, Any]) -> set[str]:
        """The refusal codes of a move payload."""
        return {r["code"] for r in payload.get("refusals", [])}

    def test_LANE_KEEPS_PROOF_AC01_runs_before_a_lane_switch_count(self) -> None:
        # LANE-KEEPS-PROOF-AC01: after `specone lane <ID> full` (note `lane switch`)
        # the red and green runs from before the switch still count.
        payload = self.leave("lane switch")
        self.assertNotIn("red_green_missing", self.refusal_codes(payload), payload)

    def test_LANE_KEEPS_PROOF_AC01_other_returns_need_new_runs(self) -> None:
        # LANE-KEEPS-PROOF-AC01: any other return to implementing still needs its
        # own red and green runs.
        payload = self.leave("review fix")
        self.assertIn("red_green_missing", self.refusal_codes(payload), payload)


if __name__ == "__main__":
    unittest.main()
