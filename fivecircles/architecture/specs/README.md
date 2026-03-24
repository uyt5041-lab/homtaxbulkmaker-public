# HometaxBulkMaker – Specification

> **Agent Orchestration**: See `agent-orchestrator.md` for active agent roles and session management.

- Read `fivecircles/agent-guidelines.md`.
- Read `fivecircles/agent/mcp-instruction.md` for tool usage protocols (Mandatory for tool discovery).

- Agent-only operational guidance lives in `fivecircles/agent-guidelines.md` and is non-authoritative.

This specification is divided by responsibility.

## Authority Order (Strict)

> **⚠️ Authority Principle**: The ultimate **Source of Truth** in this repository is the local file set prefixed with `requiremnet-origin-*`.
> Files prefixed with `requiremnet-origin-*` are the current authoritative requirement mirrors managed by Team Member C (Intelligence & Filter).
> Notion is treated as an upstream collaboration space, but repository work must follow the latest `requiremnet-origin-*` files.

0. requiremnet-origin-* (Current Repository SoT)
   - `fivecircles/requirements/requirement-origin-.md`: Main requirements source of truth.
   - `fivecircles/requirements/requirement-origin-ui-mvp.md`: UI and single-screen MVP source of truth.

0.1 Notion HometaxBulkMaker Space (Upstream Reference)
   - Collaboration and discussion space only.
   - If Notion and local mirrors differ, the latest `requiremnet-origin-*` files in this repo take precedence.

1. `fivecircles/requirements/current.md`
   - Working requirements under discussion.
2. `fivecircles/requirements/decisions.md`
   - Confirmed requirement decisions and settled rules.
3. `fivecircles/requirements/requirement-origin-.md`
   - Main product requirement baseline.
4. `fivecircles/requirements/requirement-origin-ui-mvp.md`
   - UI requirement baseline.
5. `fivecircles/architecture/specs/api-contract.md`
   - Interface and contract notes for the current project.
6. `fivecircles/architecture/specs/implementation-rules.md`
   - Implementation constraints and working rules.
7. `fivecircles/work/update.md`
   - Execution log and latest working context.
8. `README.md`
   - Run, package, and test instructions for this repository.
9. `app/db.py`
   - Runtime database schema source used by the MVP.
10. `app/parsers/hometax.py`
   - Hometax download parsing rules.
11. `app/exporters/hometax_upload.py`
   - Hometax upload template export rules.
12. `app/io/excel.py`
   - Excel read and `.xls -> .xlsx` conversion policy.
If any document conflicts with a higher-priority document,
the higher-priority document takes precedence.

## Language Policy
- Korean is acceptable for product and operational documents in this repository.
- Preserve the existing language of a document unless there is a clear reason to change it.

## Agent Constraint (Mandatory)
- **DO NOT** modify any files in `specs/`, policy files (e.g., `workpolicy.md`, `testpolicy.md`), or `architecture/todolist.md` without explicit user permission.

## Work Folder Policy
- Planning tasks are tracked in `architecture/` (e.g., `architecture/todolist.md`); implementation notes remain in `work/`.
- `work/` must align with this spec and the current app behavior defined in `requirements/`, `architecture/specs/`, and `app/`.
- New requests trigger a fresh requirements analysis; maintenance means re-entering the cycle with specs as the baseline.

## Development Cycle
- Requirements: `fivecircles/requirements/`
- Design: `fivecircles/architecture/specs/`
- Implementation: `app/`, `streamlit_app.py`, packaging scripts
- Test: `tests/` and `fivecircles/test/`
- Maintenance: `fivecircles/maintenance/`, followed by sync into `fivecircles/work/` and `fivecircles/architecture/todolist.md`

## Requirements Governance
- Requirements are finalized through user + agent discussion.
- Confirmed rules are recorded in `fivecircles/requirements/` and, when needed, mirrored into `requiremnet-origin-*`.
- Based on confirmed rules, tasks are extracted into `architecture/todolist.md`.
- Implementation follows `architecture/todolist.md`, and execution logs are recorded in `work/`.
- After implementation, run tests and record error logs + fixes in `test/errorlogs/`, then update the todo list.
- Repeat implement → test until issues are resolved.
- After tests pass, enter maintenance as the final stage of the cycle and review `fivecircles/maintenance/` for new requests, changed policy, or follow-up work.
- Confirmed maintenance outcomes are then synced back into `requirements/`, `architecture/specs/`, `work/`, and `architecture/todolist.md` as needed before the next cycle starts.

## Runtime Stack Policy
- Application runtime is Python 3 with a Streamlit UI entrypoint at `streamlit_app.py`.
- Persistence uses SQLite through the standard `sqlite3` module and schema setup in `app/db.py`.
- Excel handling uses `pandas`, `openpyxl`, and optional `LibreOffice` conversion for legacy `.xls`.
- Business logic is organized under `app/services/`, `app/parsers/`, `app/exporters/`, and `app/io/`.
- Packaging currently targets macOS desktop distribution via PyInstaller and `scripts/build_macos_app.sh`.
- Future mobile wrappers may exist, but the current source of truth is the Streamlit-based MVP.

## Test Policy
- Primary automated tests run with `pytest`.
- Core coverage should include parser, importer, client merge, issue creation, and exporter flows.
- Prefer sample-file integration tests for upload/import behavior and smoke tests for the Streamlit service path.
- Manual verification should cover upload, client search/select, draft creation, and export/download in Streamlit.

## Agent Scoring
- Use `scoring/agent-scoring-policy.md` and code toward maximizing score while obeying higher-priority specs.
- Record per-task scoring and totals in `scoring/log-score.md`.
- Aim to reach the highest total score with the fewest attempts.
