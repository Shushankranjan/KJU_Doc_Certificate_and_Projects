from __future__ import annotations

from pydantic import BaseModel, Field

from app import llm
from app.prompts._shared import SYSTEM_PREAMBLE, constraints_block, requirements_block
from app.schemas import (
    ArchitectureOption,
    Constraints,
    Recommendation,
    RequirementsInput,
)


class OptionsAndRecommendation(BaseModel):
    options: list[ArchitectureOption] = Field(min_length=3, max_length=3)
    recommendation: Recommendation


SYSTEM = SYSTEM_PREAMBLE + """
Your task: read the user's requirements and constraints carefully, then select and design exactly 3 AWS architectures that are the BEST FIT for their specific choices.

You have a palette of 8 possible paradigms to draw from — choose the 3 most relevant ones based on the requirements:

PALETTE (pick exactly 3):
A. id "opt-serverless"    | paradigm "serverless"   — Lambda, API Gateway, DynamoDB, EventBridge, Cognito.
   BEST FOR: lean budgets, spiky/unpredictable traffic, fast time-to-market, low ops teams.

B. id "opt-container"     | paradigm "container"    — ECS Fargate, ALB, RDS Aurora, ElastiCache Redis, ECR.
   BEST FOR: standard web apps or APIs, medium-scale, predictable traffic, balanced ops.

C. id "opt-traditional"   | paradigm "traditional"  — EC2 with ASG, ALB, RDS, S3.
   BEST FOR: lift-and-shift, tight budget control, teams comfortable with server management.

D. id "opt-hybrid"        | paradigm "hybrid"       — ECS Fargate core + Lambda async workers, RDS + S3.
   BEST FOR: mixed workloads needing both long-running services and event-triggered jobs.

E. id "opt-event-driven"  | paradigm "serverless"   — SNS, SQS, Lambda consumers, DynamoDB Streams, Step Functions.
   BEST FOR: data pipelines, IoT, async processing, decoupled microservices, high-volume event streams.

F. id "opt-microservices" | paradigm "container"    — EKS (Kubernetes), API Gateway, per-service RDS, AWS App Mesh.
   BEST FOR: large engineering teams, 100k+ users, complex domains, high operational maturity.

G. id "opt-edge"          | paradigm "serverless"   — CloudFront Functions, Lambda@Edge, DynamoDB Global Tables, Route 53 latency routing.
   BEST FOR: global audiences, ultra-low latency, CDN-heavy apps, media/content delivery.

H. id "opt-data-lake"     | paradigm "hybrid"       — S3 Data Lake, Glue ETL, Athena, Redshift Serverless, QuickSight + ECS API layer.
   BEST FOR: analytics platforms, ML workloads, data pipelines, reporting dashboards.

SELECTION RULES — based on the user's home screen choices:
- app_type = "data_pipeline" or "ml_workload"  → strongly prefer E (event-driven) and H (data-lake).
- app_type = "iot"                             → strongly prefer E (event-driven) and A (serverless).
- expected_users = "over_1m" or "100k_1m"      → prefer F (microservices) and D (hybrid).
- expected_users = "under_1k" or "1k_10k"      → prefer A (serverless) and C (traditional).
- budget_tier = "lean"                          → prefer A (serverless) and C (traditional); avoid F (microservices).
- budget_tier = "scale"                         → prefer F (microservices) and D (hybrid).
- data_sensitivity = "health" (HIPAA)           → prefer B (container) and F (microservices) for strong isolation.
- region_preference mentions multiple regions   → prefer G (edge) and F (microservices).
- compliance includes "hipaa" or "pci_dss"      → avoid A pure serverless if isolation is needed; prefer B, F.

After applying the rules, pick the 3 paradigms that best match and design them in full detail.

For each of the 3 chosen options provide:
- name: short descriptive title tailored to the user's project.
- summary: one-sentence pitch that references their specific workload.
- services: 5-10 real AWS services with a concrete role and category.
- rationale: 2-3 sentences explaining why THIS paradigm fits THESE specific constraints.
- tradeoffs: 3-5 pros, 3-5 cons, and a "best when" sentence grounded in the user's context.
- estimated_monthly_cost_usd: realistic low/high monthly USD range with a category breakdown and assumptions.
- operational_complexity, scalability_ceiling, security_posture, time_to_deploy.

Then the recommendation:
- selected_option_id must be one of the three chosen option ids.
- rationale: 2-3 paragraphs citing the user's specific constraints that drove the choice.
- why_not_others: one entry for each of the other two options explaining why it loses for THESE constraints.
"""


def run(requirements: RequirementsInput, constraints: Constraints) -> OptionsAndRecommendation:
    user_message = (
        f"{requirements_block(requirements)}\n\n"
        f"{constraints_block(constraints)}\n\n"
        "Based on the requirements and constraints above, select the 3 best-fitting paradigms "
        "from the palette and design them fully. Then provide the recommendation."
    )
    return llm.generate_structured(
        system=SYSTEM,
        messages=[("user", user_message)],
        schema=OptionsAndRecommendation,
    )
