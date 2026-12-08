from __future__ import annotations

"""Generate 5 perspective Mermaid diagrams for a selected architecture."""

import logging

from app import llm
from app.llm_errors import LLMError
from app.mermaid_validator import validate_mermaid
from app.prompts._shared import SYSTEM_PREAMBLE, constraints_block
from app.schemas import ArchitectureOption, Constraints, Diagram

logger = logging.getLogger("architect.prompts.diagram_views")

# ---------------------------------------------------------------------------
# Shared Mermaid syntax rules (injected into every view prompt)
# ---------------------------------------------------------------------------
_SYNTAX_RULES = """
Strict Mermaid syntax rules:
- First line must be exactly "flowchart TB".
- All node IDs: short lowercase alphanumeric only (alb, ecs, rds). No hyphens.
- Labels in square brackets e.g. alb[Application Load Balancer].
- Cylinder shape for data stores: rds[(RDS PostgreSQL)].
- Edges: --> with optional quoted labels  alb --> |"routes"| ecs
- Subgraphs: subgraph id ["Title"] ... end  — every subgraph MUST close with end.
- Max 20 nodes total. No icons, no URLs, no style/classDef/click statements.
- Output only valid JSON matching the schema. No markdown fences, no commentary.
"""

# ---------------------------------------------------------------------------
# Per-view system prompts
# ---------------------------------------------------------------------------

_VIEW_PROMPTS: list[tuple[str, str]] = [
    (
        "Full Architecture",
        SYSTEM_PREAMBLE + _SYNTAX_RULES + """
Your task: draw the COMPLETE end-to-end architecture diagram.
Include every major service from the selected option — users, edge/CDN layer, compute, database,
storage, auth, and monitoring — grouped in meaningful subgraphs (Edge, VPC, Private Subnets, etc.).
Show all primary request and data flows with labelled edges.
Title format: "<OptionName> — Full Architecture"
""",
    ),
    (
        "Network / VPC",
        SYSTEM_PREAMBLE + _SYNTAX_RULES + """
Your task: draw the NETWORK TOPOLOGY diagram.
Focus exclusively on network components: VPC, public subnets, private subnets, isolated subnets,
Internet Gateway, NAT Gateway, security groups (shown as subgraph boundaries), Route 53,
Load Balancers, VPC Endpoints, and PrivateLink connections.
Omit application-level logic; show only how traffic is routed and isolated.
Title format: "<OptionName> — Network / VPC"
""",
    ),
    (
        "Data Flow",
        SYSTEM_PREAMBLE + _SYNTAX_RULES + """
Your task: draw the DATA FLOW diagram.
Trace how data enters, is processed, stored, and retrieved through the system.
Show: user request → API gateway/load balancer → compute layer → primary database →
any caches, queues, or streams → storage → response back.
Annotate edges with what data is flowing (e.g. "SQL query", "cache hit", "S3 upload").
Omit network/firewall details; focus on data movement and transformation.
Title format: "<OptionName> — Data Flow"
""",
    ),
    (
        "Security Layers",
        SYSTEM_PREAMBLE + _SYNTAX_RULES + """
Your task: draw the SECURITY LAYERS diagram.
Show all security controls and boundaries: WAF, Shield, CloudFront, Cognito/IAM for auth,
Security Groups and NACLs (as subgraph boundaries), KMS encryption points,
Secrets Manager, GuardDuty, CloudTrail, and VPC private endpoints.
Annotate edges with the security mechanism in use (TLS, IAM Role, KMS, etc.).
Omit generic compute details; focus on where and how security is enforced.
Title format: "<OptionName> — Security Layers"
""",
    ),
    (
        "Scaling View",
        SYSTEM_PREAMBLE + _SYNTAX_RULES + """
Your task: draw the SCALING / HIGH-AVAILABILITY diagram.
Show how the system scales: Auto Scaling Groups, ECS service autoscaling,
Lambda concurrency, ALB with multiple targets, Multi-AZ database replicas,
read replicas, ElastiCache cluster nodes, CloudFront distribution, and
any queue/stream buffering that absorbs traffic spikes.
Annotate edges with scaling triggers or replication direction (e.g. "ASG scale-out", "async replication").
Title format: "<OptionName> — Scaling View"
""",
    ),
]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _user_msg(view_name: str, option: ArchitectureOption, constraints: Constraints) -> str:
    return (
        f"Selected architecture option:\n{option.model_dump_json(indent=2)}\n\n"
        f"{constraints_block(constraints)}\n\n"
        f"Generate the '{view_name}' diagram now."
    )


def _generate_one(system: str, user_msg: str) -> Diagram:
    """Generate a single diagram with self-healing on parse failure."""
    retries = llm.get_max_retries()
    messages: list[llm.Message] = [("user", user_msg)]

    for attempt in range(retries + 1):
        diagram = llm.generate_structured(system=system, messages=messages, schema=Diagram)
        ok, error = validate_mermaid(diagram.mermaid_source)
        if ok:
            return diagram
        logger.warning("diagram view failed validation", extra={"attempt": attempt + 1, "error": error})
        if attempt == retries:
            raise LLMError(
                "Generated Mermaid diagram failed validation after retries",
                code="mermaid_validation_failed",
                details={"error": error},
            )
        messages = messages + [
            ("model", diagram.mermaid_source),
            (
                "user",
                f"Your Mermaid source failed to parse:\n{error}\n"
                "Re-emit the full corrected diagram JSON only.",
            ),
        ]

    raise LLMError("Unreachable", code="mermaid_validation_failed")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run(option: ArchitectureOption, constraints: Constraints) -> list[Diagram]:
    """Generate all 5 architecture perspective diagrams."""
    diagrams: list[Diagram] = []
    for view_name, system in _VIEW_PROMPTS:
        try:
            diagram = _generate_one(system, _user_msg(view_name, option, constraints))
            diagrams.append(diagram)
        except Exception:
            logger.exception("Failed to generate diagram view '%s'; skipping.", view_name)
            # Provide a minimal fallback so the response is still valid
            diagrams.append(Diagram(
                title=f"{option.name} — {view_name} (unavailable)",
                mermaid_source=(
                    f"flowchart TB\n"
                    f"    note[\"Diagram for '{view_name}' could not be generated\"]\n"
                ),
            ))
    return diagrams
