# 0013: Engineering standards

- Status: accepted; superseded in part by D0060 (the decision template is `docs/decisions/TEMPLATE.md`)
- Date: 2026-11-30
- Decided by: product owner ("a standard like Google and big tech use")

## Decision
| Area | Standard | Enforced by |
|---|---|---|
| Python style | Google Python Style Guide, 100-column lines | ruff (`E,F,W,I,B,UP,SIM,N,RUF`) |
| Docstrings | Google style | ruff `D` with `convention = "google"` |
| Types | Type hints everywhere, `mypy --strict` | mypy in CI |
| Security lint | Bandit rules | ruff `S` |
| Tests | Tests first; every test cites an AC ID | `fspec validate` (Phase 1.1) |
| Design records | Architecture decision records | `docs/decisions/`, `templates/decision.md` |
| Commits | Conventional Commits, `Spec: <ID>` trailer | review |
| Versions | Semantic Versioning, Keep a Changelog | review |
| CI supply chain | Actions pinned to SHAs, least-privilege permissions, 14-day update cooldown | CI config, Dependabot |
| Repo hygiene | `.editorconfig`, `CONTRIBUTING.md`, `SECURITY.md`, MIT `LICENSE` | review |

The same standards apply to markdown written by fspec agents: specs, design
docs and change notes follow the templates in `templates/`.
