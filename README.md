# Multi Tool Support Triage Agent

A deterministic multi round support triage system built with the Google Gemini Python SDK (`google_genai`), Pydantic validation, immutable backend records, and `rich` terminal telemetry targeting `gemini-3.5-flash-lite`.

Repository: https://github.com/mantisdarling/Multi-Tool-Triage-Agent

## Architecture Overview

Reliable support triage depends on clear iteration limits, validated tool inputs, and replies grounded in real account and order records. Automatic client side tool execution stays disabled so the bounded loop can inspect every tool call, argument payload, result, escalation decision, and final reply step by step.

```
[ Support Ticket (tickets.json) ]
        │
        ▼
[ Gemini Engine ] (Model: gemini-3.5-flash-lite, temperature: 0.0)
        │
        ▼ (Emits structured function call requests)
[ Pydantic Validation & Read Only TOOL_REGISTRY ]
        │
        ▼ (Executes deterministic local Python tools)
[ Immutable State Store ] (MappingProxyType and frozen dataclasses)
        │
        ▼ (Appends FunctionResponse back into conversation loop)
[ Bounded Loop Controller ] (Max 5 rounds, rate limit backoff, warning on cap)
        │
        ▼
[ Grounded Category & Draft Reply ]
```

## Five Tool Workflow

Every tool accepts Pydantic validated inputs and returns structured dictionaries:

1. `classify_ticket_category(text)`: Categorizes ticket subject and body into `billing`, `shipping`, `bug`, or `other` using compiled word boundary keyword rules, confidence scoring, and matched keyword breakdown.
2. `lookup_customer(email)`: Normalizes customer email casing and retrieves customer ID, full name, account tier, and linked `order_ids`.
3. `lookup_order_status(order_id)`: Normalizes order identifier casing and retrieves fulfillment status (`processing`, `in_transit`, `out_for_delivery`, `delivered`), carrier, tracking number, delivery dates, items, and order total.
4. `check_refund_eligibility(order_id)`: Evaluates refund eligibility against delivery completion, final sale flags, prior refund state, and elapsed days relative to `REFERENCE_DATE` (`2026-12-01`) and `return_window_days` (`30`).
5. `escalate_to_human(reason)`: Routes uncertain, contradictory, missing order, software bug, or high risk tickets to a specialist queue (`trust_and_safety`, `engineering_oncall`, or `senior_support`) with a deterministic `ESC_` receipt and SLA target.

## Multi Round Execution Loop and Safety Cap

The triage engine in `src/agent.py` manages multi step reasoning across rounds:

* **Iterative Tool Chaining:** A ticket without an order ID (`TKT_102`) triggers `classify_ticket_category`, then `lookup_customer`, and then `lookup_order_status` across rounds before synthesizing a reply. Refund tickets (`TKT_104` through `TKT_107`) check both `lookup_order_status` and `check_refund_eligibility`.
* **Bounded Safety Cap (`MAX_ITERATIONS = 5`):** Prevents runaway loops on ambiguous or conflicting inputs. When the round limit is reached without a terminal response, `run_triage_agent` logs a `WARNING` via Python `logging`, renders an `Execution Limit Exceeded` alert panel, sets `hit_safety_cap=True`, and flags the ticket for human review.
* **Rate Limit Resilience:** `_generate_with_backoff` handles HTTP 429 transient throttling with parsed retry delays so full batch runs complete reliably on free tier quotas.
* **Runtime State Immutability:** All backend tables (`CUSTOMERS`, `ORDERS`), `TOOL_REGISTRY`, `ToolTraceEntry`, `SupportTicket`, and `TriageResult` objects use `MappingProxyType` and `@dataclass(frozen=True)`.

## Repository Structure

```
triageAgent/
  .env.example
  .gitignore
  requirements.txt
  README.md
  tickets.json
  assets/
    multi_tool_triage.png
    batch_summary_and_safety_cap.png
    offline_pytest_suite.png
  src/
    __init__.py
    config.py
    database.py
    tickets.py
    tools.py
    instructions.py
    agent.py
    main.py
  tests/
    __init__.py
    test_config_and_data.py
    test_tools.py
    test_agent.py
```

## Terminal Execution Outputs

### Multi Round Tool Chaining (`TKT_102`)
When an incoming ticket omits the order identifier, the triage agent chains `classify_ticket_category`, `lookup_customer`, and `lookup_order_status` across rounds before synthesizing the final customer reply:

![Multi tool triage execution output](assets/multi_tool_triage.png)

### Batch Summary, Escalation Tracking, and Safety Cap
Running across all 14 sample tickets summarizes category splits, multi tool usage, human escalation rate (`50.0%`), and bounded loop enforcement (`TKT_CAP_VERIFY` hitting `max_iterations=1` with a logged warning):

![Batch summary and safety cap verification output](assets/batch_summary_and_safety_cap.png)

### Offline Verification Suite (`pytest`)
All 21 unit tests execute deterministically without an API key or network connectivity:

![Offline pytest suite output](assets/offline_pytest_suite.png)

## Live Evaluation and Instruction Tuning Findings

Running the full 14 ticket dataset (`tickets.json`) live revealed concrete tool selection issues during manual review:

* **Before Tuning:** On `TKT_109` (checkout HTTP 500) and `TKT_110` (iOS login crash), the agent skipped `escalate_to_human` and offered unverified restart/reinstall advice on `TKT_110`. On `TKT_111` (webhook 504 timeout), it unnecessarily looked up a physical Smart Desk Lamp order. On `TKT_113` (missing `ORD_9999`), it escalated without first checking the customer's real order history via `lookup_customer`.
* **Adjustments Applied:** Updated `ESCALATE_TOOL_DECLARATION` and `ORDER_TOOL_DECLARATION` descriptions in `src/tools.py` and refined `TRIAGE_SYSTEM_INSTRUCTION` in `src/instructions.py` to require engineering escalation for crashes and HTTP 500/504 bugs, restrict order lookups to order related inquiries, mandate `lookup_customer` verification before escalating missing orders, and require verbatim tracking number transcription.
* **Verified After Tuning:** All `14/14` tickets completed (`billing=6`, `shipping=4`, `bug=3`, `other=1`), `14/14` invoked at least two distinct tools, `TKT_109` through `TKT_111` escalated cleanly without unrelated order lookups or invented troubleshooting steps, `TKT_113` verified Maya Kapoor's real orders (`ORD_5001`, `ORD_5002`) prior to escalating, `7` tickets (`50.0%`) used `escalate_to_human`, and `TKT_CAP_VERIFY` (`max_iterations=1`) verified the safety cap warning and red alert panel.

## Setup and Usage

Create and activate a virtual environment, then install dependencies:

```powershell
git clone https://github.com/mantisdarling/Multi-Tool-Triage-Agent.git
cd Multi-Tool-Triage-Agent
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Create `.env` from `.env.example` and add your Gemini API key:

```powershell
cp .env.example .env
```

```
GEMINI_API_KEY=your_actual_api_key_here
```

Run the live 14 ticket triage batch and safety cap verification:

```powershell
python src/main.py
```

## Offline Unit Tests

Run the full offline `pytest` suite without network access or an API key:

```powershell
pytest -v
```

All `21` unit tests verify credential guards, immutable data structures, ticket schema normalization, all five tools, mock multi round tool chaining, escalation tracking, rate limit backoff recovery, and safety cap warning logs.
