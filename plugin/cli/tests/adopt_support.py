"""Fixture builders for the `specone adopt` tests (spec: ADOPT-AC01, ADOPT-AC02).

Adopted AC IDs are never written literally in a test file: `ac_id` builds
them from parts, otherwise specone's own `specone trace` would report them as
`unknown_ac` (ADOPT design, Test plan).
"""

from __future__ import annotations

from collections.abc import Sequence

SK_AUTH = "specs/003-user-auth/spec.md"
SK_EXPORT = "specs/20260319-143022-export/spec.md"
SP_LOGIN = "docs/superpowers/plans/2026-12-01-login.md"
SP_EMPTY = "docs/superpowers/plans/2026-12-02-empty.md"


def ac_id(prefix: str, number: int) -> str:
    """Builds an AC ID from its parts.

    Args:
        prefix: The spec ID.
        number: The AC number.

    Returns:
        `<prefix>-AC<nn>`.
    """
    return f"{prefix}-AC{number:02d}"


def scenario(given: str, when: str, then: str, number: int = 1) -> str:
    """Builds one numbered Spec Kit acceptance scenario line.

    Args:
        given: The Given clause.
        when: The When clause.
        then: The Then clause.
        number: The list number.

    Returns:
        The scenario line.
    """
    return f"{number}. **Given** {given}, **When** {when}, **Then** {then}\n"


def story(number: int, title: str, scenarios: Sequence[str], priority: str = "P1") -> str:
    """Builds one Spec Kit user story section.

    Args:
        number: The story number.
        title: The story title.
        scenarios: The scenario lines (from `scenario`).
        priority: The priority label.

    Returns:
        The section text, ending with the `---` separator.
    """
    return (
        f"### User Story {number} - {title} (Priority: {priority})\n\n"
        "A user wants this.\n\n"
        "**Why this priority**: it matters.\n\n"
        "**Independent Test**: can be tested alone.\n\n"
        "**Acceptance Scenarios**:\n\n" + "".join(scenarios) + "\n---\n\n"
    )


def speckit_spec(title: str, stories: Sequence[str], *, extra: str = "") -> str:
    """Builds a Spec Kit feature spec in the shape of `templates/spec-template.md`.

    Args:
        title: The feature name.
        stories: The user story sections (from `story`).
        extra: Text added after the stories, before Edge Cases.

    Returns:
        The spec text, with Edge Cases, FR- and SC- lines that give no AC.
    """
    return (
        f"# Feature Specification: {title}\n\n"
        "**Feature Branch**: `003-user-auth`\n"
        "**Created**: 2026-12-01\n"
        "**Status**: Draft\n\n"
        "<!--\n  IMPORTANT: User stories should be PRIORITIZED.\n"
        "  1. **Given** a commented scenario, **When** read, **Then** ignored\n-->\n\n"
        "## User Scenarios & Testing *(mandatory)*\n\n"
        + "".join(stories)
        + extra
        + "### Edge Cases\n\n"
        "- What happens when **Given** the network is down?\n\n"
        "## Requirements *(mandatory)*\n\n"
        "### Functional Requirements\n\n"
        "- **FR-001**: System MUST let users sign in.\n"
        "- **FR-002**: System MUST lock after 5 tries.\n\n"
        "## Success Criteria *(mandatory)*\n\n"
        "### Measurable Outcomes\n\n"
        "- **SC-001**: Users sign in within 5 seconds.\n"
    )


AUTH_SPEC = speckit_spec(
    "User Auth",
    [
        story(
            1,
            "Sign in with email",
            [
                scenario(
                    "a registered user", "they enter the right password", "they see the dashboard"
                ),
                scenario(
                    "a registered user", "they enter a wrong password", "they see an error", 2
                ),
            ],
        ),
        story(
            2,
            "Sign out",
            [scenario("a signed-in user", "they press sign out", "they see the sign-in page")],
            "P2",
        ),
    ],
)

EXPORT_SPEC = speckit_spec(
    "Export",
    [story(1, "Export a list", [scenario("a list", "the user exports it", "a CSV downloads")])],
)


def task(
    number: int,
    name: str,
    *,
    files: Sequence[str] = ("- Create: `src/session.py`", "- Test: `tests/test_session.py`"),
    test_step: bool = True,
) -> str:
    """Builds one Superpowers `### Task N:` section (writing-plans 7.0.2 shape).

    Args:
        number: The task number.
        name: The task name.
        files: The `**Files:**` bullet lines.
        test_step: Whether the task has a test step with Run and Expected lines.

    Returns:
        The task section.
    """
    text = f"### Task {number}: {name}\n\n**Files:**\n" + "".join(f"{f}\n" for f in files) + "\n"
    if test_step:
        text += (
            "- [ ] **Step 1: Write the failing test**\n\n"
            "```python\ndef test_x():\n    assert False\n```\n\n"
            "- [ ] **Step 2: Run test to verify it fails**\n\n"
            f"Run: `pytest tests/test_{number}.py -v`\n"
            'Expected: FAIL with "not defined"\n\n'
        )
    text += "- [ ] **Step 3: Write minimal implementation**\n\n- [ ] **Step 4: Commit**\n\n"
    return text


def plan(
    title: str, tasks: Sequence[str], *, spec: str | None = None, goal: str = "Users sign in."
) -> str:
    """Builds a Superpowers plan.

    Args:
        title: The feature name.
        tasks: The task sections (from `task`).
        spec: The `**Spec:**` value, or None for no Spec line.
        goal: The `**Goal:**` value.

    Returns:
        The plan text.
    """
    head = (
        f"# {title} Implementation Plan\n\n"
        "> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:executing-plans.\n\n"
        f"**Goal:** {goal}\n\n"
        "**Architecture:** One module.\n\n"
        "**Tech Stack:** Python 3.12\n\n"
    )
    if spec is not None:
        head += f"**Spec:** {spec}\n\n"
    return head + "---\n\n" + "".join(tasks)


LOGIN_PLAN = plan(
    "Login",
    [
        task(1, "Session store"),
        task(
            2,
            "Login form",
            files=("- Modify: `src/app.py:123-145`", "- Test: `tests/test_login.py`"),
        ),
        task(3, "Rate limit"),
        task(4, "Docs", files=("- Modify: `README.md`",), test_step=False),
    ],
    spec="`docs/superpowers/specs/2026-12-01-login-design.md`",
)

EMPTY_PLAN = plan("Empty", [])
