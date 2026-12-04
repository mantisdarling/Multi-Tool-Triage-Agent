"""Application entrypoint running batch support ticket triage and safety cap verification."""

import logging
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Dict, Sequence, Tuple
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.agent import TriageResult, run_triage_agent
from src.config import get_model_name
from src.tickets import SupportTicket, load_tickets

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logging.getLogger("httpx2").setLevel(logging.WARNING)
logging.getLogger("google_genai").setLevel(logging.WARNING)

console = Console()


@dataclass(frozen=True)
class TriageBatchSummary:
    """Immutable metrics summary across a completed batch of triage runs."""

    total_tickets: int
    category_counts: MappingProxyType
    multi_tool_tickets: int
    escalation_count: int
    safety_cap_hits: int


def compute_batch_summary(results: Sequence[TriageResult]):
    """Aggregate category distribution, multi tool usage, escalations, and cap hits."""
    counts: Dict[str, int] = {
        "billing": 0,
        "shipping": 0,
        "bug": 0,
        "other": 0,
    }
    multi_tool_tickets = 0
    escalation_count = 0
    safety_cap_hits = 0

    for item in results:
        category_key = item.suggested_category if item.suggested_category in counts else "other"
        counts[category_key] += 1
        if len(set(item.tools_called)) >= 2:
            multi_tool_tickets += 1
        if item.escalated:
            escalation_count += 1
        if item.hit_safety_cap:
            safety_cap_hits += 1

    return TriageBatchSummary(
        total_tickets=len(results),
        category_counts=MappingProxyType(counts),
        multi_tool_tickets=multi_tool_tickets,
        escalation_count=escalation_count,
        safety_cap_hits=safety_cap_hits,
    )


def render_summary_table(summary: TriageBatchSummary, results: Sequence[TriageResult]):
    """Render per ticket triage results and aggregate escalation telemetry."""
    ticket_table = Table(title="Ticket Triage Results", show_lines=True)
    ticket_table.add_column("Ticket", style="cyan", no_wrap=True)
    ticket_table.add_column("Category", style="green", no_wrap=True)
    ticket_table.add_column("Tools Called", style="yellow")
    ticket_table.add_column("Escalated", style="magenta", no_wrap=True)
    ticket_table.add_column("Rounds", justify="right", no_wrap=True)

    for item in results:
        tools_label = ", ".join(item.tools_called) if item.tools_called else "none"
        ticket_table.add_row(
            item.ticket_id,
            item.suggested_category,
            tools_label,
            "yes" if item.escalated else "no",
            str(item.rounds_used),
        )

    console.print(ticket_table)

    escalation_rate = (
        round((summary.escalation_count / summary.total_tickets) * 100, 1)
        if summary.total_tickets > 0
        else 0.0
    )
    metrics_body = (
        f"Total Tickets Processed: {summary.total_tickets}\n"
        f"Categories: billing={summary.category_counts['billing']}, "
        f"shipping={summary.category_counts['shipping']}, "
        f"bug={summary.category_counts['bug']}, "
        f"other={summary.category_counts['other']}\n"
        f"Multi Tool Tickets (2+ distinct tools): {summary.multi_tool_tickets}\n"
        f"Human Escalations: {summary.escalation_count} ({escalation_rate}%)\n"
        f"Safety Cap Hits: {summary.safety_cap_hits}"
    )
    console.print(
        Panel(
            metrics_body,
            title="Batch Triage Telemetry Summary",
            border_style="bold green",
        )
    )


def run_safety_cap_verification():
    """Verify bounded loop enforcement with a deliberately confusing ticket and tight cap."""
    confusing_ticket = SupportTicket(
        ticket_id="TKT_CAP_VERIFY",
        subject="Contradictory refund, bug, and unknown order escalation check",
        body=(
            "Check my account maya.kapoor@example.com, inspect ORD_5002 and ORD_9999, "
            "run refund eligibility, and explain whether my broken checkout error "
            "qualifies for an immediate chargeback override."
        ),
        customer_email="maya.kapoor@example.com",
        order_id="ORD_5002",
    )
    console.print(
        Panel(
            "Running Bounded Loop Safety Cap Verification (max_iterations=1)",
            title="Safety Cap Stress Verification",
            border_style="bold red",
        )
    )
    return run_triage_agent(confusing_ticket, max_iterations=1)


def run_batch_triage(delay_seconds: float = 0.5):
    """Execute multi tool triage sequentially across all tickets in tickets.json."""
    tickets: Tuple[SupportTicket, ...] = load_tickets()
    model_name = get_model_name()

    console.print(
        Panel(
            f"Starting Multi Tool Support Triage Suite ({len(tickets)} tickets)\n"
            f"Model: {model_name}",
            title="Support Triage Agent Suite",
            border_style="bold blue",
        )
    )

    results = []
    for index, ticket in enumerate(tickets, start=1):
        console.print(
            Panel(
                f"Ticket {index} of {len(tickets)}: {ticket.ticket_id}\n"
                f"Subject: {ticket.subject}",
                title=f"Processing {ticket.ticket_id}",
                border_style="cyan",
            )
        )
        result = run_triage_agent(ticket)
        results.append(result)
        if index < len(tickets) and delay_seconds > 0:
            time.sleep(delay_seconds)

    summary = compute_batch_summary(results)
    render_summary_table(summary, results)
    cap_result = run_safety_cap_verification()
    return results, summary, cap_result


if __name__ == "__main__":
    run_batch_triage()
