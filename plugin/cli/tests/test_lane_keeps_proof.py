"""LANE-KEEPS-PROOF: a lane switch keeps the red and green runs."""

from __future__ import annotations

import unittest
from typing import Any

from tests.flow_support import write_state
from tests.test_workflow import SPEC, WorkflowCase, entry, path_to, run


def switched_history(
    note: str, *, frm: str = "implementing", to: str = "approved"
) -> list[dict[str, Any]]:
    """A path to implementing, a move back (a lane switch by default), and in again.

    Args:
        note: The note of the move back (`lane switch` for a switch).
        frm: The state the move back leaves (`implementing` or `verifying`).
        to: The state the move back enters (`approved` for `specone lane`).

    Returns:
        The history entries.
    """
    history = path_to("implementing")
    if frm == "verifying":
        history = [*history, entry("implementing", "verifying")]
    back = {**entry(frm, to), "note": note, "rework": True}
    again = [entry("approved", "planned")] if to == "approved" else []
    return [*history, back, *again, entry("planned", "implementing")]


class LaneKeepsProofAC01Test(WorkflowCase):
    """LANE-KEEPS-PROOF-AC01: red and green survive a switch to the full lane."""

    def leave(
        self, note: str, *, frm: str = "implementing", to: str = "approved"
    ) -> dict[str, Any]:
        """Records red then green before the move back, then leaves implementing.

        Args:
            note: The note of the move back.
            frm: The state the move back leaves.
            to: The state the move back enters.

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
            history=switched_history(note, frm=frm, to=to),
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

    def test_LANE_KEEPS_PROOF_AC01_switch_from_verifying_keeps_runs(self) -> None:
        # LANE-KEEPS-PROOF-AC01: `specone lane <ID> full` also works from
        # verifying; the runs recorded before it still count.
        payload = self.leave("lane switch", frm="verifying")
        self.assertNotIn("red_green_missing", self.refusal_codes(payload), payload)

    def test_LANE_KEEPS_PROOF_AC01_note_alone_is_not_a_switch(self) -> None:
        # LANE-KEEPS-PROOF Constraints (review F1): only the move to approved
        # that `specone lane` makes keeps the runs; the same note on a move
        # `state set` allows (implementing to planned) does not.
        payload = self.leave("lane switch", to="planned")
        self.assertIn("red_green_missing", self.refusal_codes(payload), payload)


if __name__ == "__main__":
    unittest.main()
