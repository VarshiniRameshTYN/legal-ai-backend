from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

DEMO_TENANT_ID = "__laccis_demo__"


def ts(year: int, month: int, day: int, hour: int = 10, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


@dataclass(frozen=True)
class SeedUser:
    id: str
    name: str
    email: str
    role: str
    created_at: datetime
    password_hash: str = ""
    nda_accepted: bool = False
    nda_rejected: bool = False


@dataclass(frozen=True)
class SeedDocument:
    id: str
    filename: str
    document_type: str
    user_id: str
    user_email: str
    user_role: str
    size: int
    status: str
    shared_with: tuple[str, ...]
    uploaded_at: datetime
    file_slug: str
    template_type: str | None = None
    is_finalized: bool = False
    client_marked_final: bool = False


@dataclass(frozen=True)
class SeedSharedContract:
    id: str
    filename: str
    document_type: str
    client_id: str
    shared_by: str
    shared_by_email: str
    message: str
    size: int
    status: str
    shared_at: datetime
    file_slug: str
    is_finalized: bool = False
    accepted_at: datetime | None = None


def _clause(
    *,
    clause_id: str,
    clause_type: str,
    content_id: str,
    content: str,
    page_number: int,
    risk: str | None = None,
    similarity_score: float | None = None,
    matched_clause: dict | None = None,
    llm_reasoning: str | None = None,
    risk_category: str | None = None,
    status: str = "pending",
) -> dict:
    row = {
        "clause_id": clause_id,
        "clause_type": clause_type,
        "content_id": content_id,
        "content": content,
        "page_number": page_number,
    }
    if risk is not None:
        row["risk"] = risk
    if similarity_score is not None:
        row["similarity_score"] = similarity_score
    if matched_clause is not None:
        row["matched_clause"] = matched_clause
    if llm_reasoning is not None:
        row["llm_reasoning"] = llm_reasoning
    if risk_category is not None:
        row["risk_category"] = risk_category
    if status:
        row["status"] = status
    return row


USERS: tuple[SeedUser, ...] = (
    SeedUser(
        id="laccis-admin-01",
        name="Aditi Krishnan",
        email="aditi.krishnan@gmail.com",
        role="admin",
        password_hash="LACCIS-DEMO-ADMIN",
        created_at=ts(2026, 1, 5, 8, 30),
    ),
    SeedUser(
        id="laccis-legal-01",
        name="Naveen Rao",
        email="naveen.rao@gmail.com",
        role="legal_team",
        password_hash="LACCIS-DEMO-LEGAL",
        created_at=ts(2026, 1, 8, 9, 10),
    ),
    SeedUser(
        id="laccis-legal-02",
        name="Sana Merchant",
        email="sana.merchant@gmail.com",
        role="legal_team",
        password_hash="LACCIS-DEMO-LEGAL",
        created_at=ts(2026, 1, 10, 9, 45),
    ),
    SeedUser(
        id="laccis-client-helio",
        name="Helio Health Systems",
        email="legal@heliohealthsystems.com",
        role="client",
        password_hash="LACCIS-DEMO-CLIENT",
        created_at=ts(2026, 1, 14, 11, 15),
        nda_accepted=True,
    ),
    SeedUser(
        id="laccis-client-northstar",
        name="Northstar Retail Pvt Ltd",
        email="contracts@northstarretail.in",
        role="client",
        password_hash="LACCIS-DEMO-CLIENT",
        created_at=ts(2026, 1, 18, 10, 40),
        nda_accepted=True,
    ),
    SeedUser(
        id="laccis-client-asteron",
        name="Asteron Mobility",
        email="legal@asteronmobility.com",
        role="client",
        password_hash="LACCIS-DEMO-CLIENT",
        created_at=ts(2026, 2, 2, 12, 0),
    ),
    SeedUser(
        id="laccis-client-bluepeak",
        name="BluePeak Foods",
        email="compliance@bluepeakfoods.in",
        role="client",
        password_hash="LACCIS-DEMO-CLIENT",
        created_at=ts(2026, 2, 12, 14, 20),
        nda_rejected=True,
    ),
)

USER_MAP = {user.id: user for user in USERS}
LEGAL_SHARE = ("laccis-admin-01", "laccis-legal-01", "laccis-legal-02")

TEMPLATES: tuple[SeedDocument, ...] = (
    SeedDocument(
        id="tmpl-laccis-nda-v3",
        filename="nifo-mutual-nda-v3.pdf",
        document_type="template",
        template_type="NDA",
        user_id="laccis-admin-01",
        user_email=USER_MAP["laccis-admin-01"].email,
        user_role="admin",
        size=186432,
        status="uploaded",
        shared_with=(),
        uploaded_at=ts(2026, 1, 6, 16, 0),
        file_slug="templates/nifo-mutual-nda-v3.pdf",
    ),
    SeedDocument(
        id="tmpl-laccis-msa-v2",
        filename="managed-services-master-agreement-v2.pdf",
        document_type="template",
        template_type="MSA",
        user_id="laccis-legal-01",
        user_email=USER_MAP["laccis-legal-01"].email,
        user_role="legal_team",
        size=243200,
        status="uploaded",
        shared_with=(),
        uploaded_at=ts(2026, 1, 11, 15, 10),
        file_slug="templates/managed-services-master-agreement-v2.pdf",
    ),
    SeedDocument(
        id="tmpl-laccis-sow-v2",
        filename="implementation-sow-template-q3-2026.pdf",
        document_type="template",
        template_type="SOW",
        user_id="laccis-legal-02",
        user_email=USER_MAP["laccis-legal-02"].email,
        user_role="legal_team",
        size=211968,
        status="uploaded",
        shared_with=(),
        uploaded_at=ts(2026, 2, 3, 13, 20),
        file_slug="templates/implementation-sow-template-q3-2026.pdf",
    ),
    SeedDocument(
        id="tmpl-laccis-ra-v1",
        filename="partner-referral-agreement-v1.pdf",
        document_type="template",
        template_type="RA",
        user_id="laccis-admin-01",
        user_email=USER_MAP["laccis-admin-01"].email,
        user_role="admin",
        size=164288,
        status="uploaded",
        shared_with=(),
        uploaded_at=ts(2026, 2, 9, 10, 15),
        file_slug="templates/partner-referral-agreement-v1.pdf",
    ),
)

CLIENT_DOCUMENTS: tuple[SeedDocument, ...] = (
    SeedDocument(
        id="doc-laccis-helio-nda-01",
        filename="helio-health-mutual-nda-redline-jan-2026.pdf",
        document_type="NDA",
        user_id="laccis-client-helio",
        user_email=USER_MAP["laccis-client-helio"].email,
        user_role="client",
        size=198240,
        status="uploaded",
        shared_with=LEGAL_SHARE,
        uploaded_at=ts(2026, 1, 20, 11, 5),
        file_slug="documents/helio-health-mutual-nda-redline-jan-2026.pdf",
    ),
    SeedDocument(
        id="doc-laccis-northstar-msa-01",
        filename="northstar-retail-master-services-redline-feb-2026.pdf",
        document_type="MSA",
        user_id="laccis-client-northstar",
        user_email=USER_MAP["laccis-client-northstar"].email,
        user_role="client",
        size=275440,
        status="approved",
        shared_with=LEGAL_SHARE,
        uploaded_at=ts(2026, 2, 19, 12, 30),
        file_slug="documents/northstar-retail-master-services-redline-feb-2026.pdf",
        is_finalized=True,
    ),
    SeedDocument(
        id="doc-laccis-asteron-sow-01",
        filename="asteron-mobility-rollout-sow-redline-apr-2026.pdf",
        document_type="SOW",
        user_id="laccis-client-asteron",
        user_email=USER_MAP["laccis-client-asteron"].email,
        user_role="client",
        size=224512,
        status="pending",
        shared_with=LEGAL_SHARE,
        uploaded_at=ts(2026, 4, 9, 15, 45),
        file_slug="documents/asteron-mobility-rollout-sow-redline-apr-2026.pdf",
    ),
    SeedDocument(
        id="doc-laccis-bluepeak-ra-01",
        filename="bluepeak-foods-referral-agreement-redline-may-2026.pdf",
        document_type="RA",
        user_id="laccis-client-bluepeak",
        user_email=USER_MAP["laccis-client-bluepeak"].email,
        user_role="client",
        size=182960,
        status="rejected",
        shared_with=LEGAL_SHARE,
        uploaded_at=ts(2026, 5, 7, 9, 25),
        file_slug="documents/bluepeak-foods-referral-agreement-redline-may-2026.pdf",
    ),
    SeedDocument(
        id="doc-laccis-helio-vendor-01",
        filename="helio-health-vendor-dpa-june-2026.pdf",
        document_type="Vendor Agreement",
        user_id="laccis-client-helio",
        user_email=USER_MAP["laccis-client-helio"].email,
        user_role="client",
        size=205312,
        status="uploaded",
        shared_with=LEGAL_SHARE,
        uploaded_at=ts(2026, 6, 12, 14, 50),
        file_slug="documents/helio-health-vendor-dpa-june-2026.pdf",
    ),
    SeedDocument(
        id="doc-laccis-northstar-sow-02",
        filename="northstar-retail-store-rollout-sow-aug-2026.pdf",
        document_type="SOW",
        user_id="laccis-client-northstar",
        user_email=USER_MAP["laccis-client-northstar"].email,
        user_role="client",
        size=216640,
        status="uploaded",
        shared_with=LEGAL_SHARE,
        uploaded_at=ts(2026, 8, 3, 13, 35),
        file_slug="documents/northstar-retail-store-rollout-sow-aug-2026.pdf",
        client_marked_final=True,
    ),
)

SHARED_CONTRACTS: tuple[SeedSharedContract, ...] = (
    SeedSharedContract(
        id="sc-laccis-helio-nda-01",
        filename="helio-onboarding-nda-for-signature.pdf",
        document_type="NDA",
        client_id="laccis-client-helio",
        shared_by="laccis-legal-01",
        shared_by_email=USER_MAP["laccis-legal-01"].email,
        message="Please review the mutual NDA before the diligence room is opened.",
        size=162400,
        status="accepted",
        shared_at=ts(2026, 1, 16, 10, 5),
        accepted_at=ts(2026, 1, 17, 9, 0),
        file_slug="contracts/helio-onboarding-nda-for-signature.pdf",
    ),
    SeedSharedContract(
        id="sc-laccis-northstar-msa-01",
        filename="northstar-managed-services-master-v2.pdf",
        document_type="MSA",
        client_id="laccis-client-northstar",
        shared_by="laccis-admin-01",
        shared_by_email=USER_MAP["laccis-admin-01"].email,
        message="Commercial terms are locked. Please confirm legal language and acceptance.",
        size=248900,
        status="admin_confirmed",
        shared_at=ts(2026, 2, 10, 17, 10),
        accepted_at=ts(2026, 2, 14, 12, 0),
        file_slug="contracts/northstar-managed-services-master-v2.pdf",
        is_finalized=True,
    ),
    SeedSharedContract(
        id="sc-laccis-asteron-sow-01",
        filename="asteron-phase-one-rollout-sow.pdf",
        document_type="SOW",
        client_id="laccis-client-asteron",
        shared_by="laccis-legal-02",
        shared_by_email=USER_MAP["laccis-legal-02"].email,
        message="Sharing the revised project scope with milestone-based acceptance language.",
        size=219650,
        status="pending_review",
        shared_at=ts(2026, 4, 1, 11, 20),
        file_slug="contracts/asteron-phase-one-rollout-sow.pdf",
    ),
    SeedSharedContract(
        id="sc-laccis-bluepeak-ra-01",
        filename="bluepeak-channel-referral-agreement.pdf",
        document_type="RA",
        client_id="laccis-client-bluepeak",
        shared_by="laccis-admin-01",
        shared_by_email=USER_MAP["laccis-admin-01"].email,
        message="Please review the revised referral fee and territory language.",
        size=175300,
        status="rejected",
        shared_at=ts(2026, 5, 3, 16, 10),
        file_slug="contracts/bluepeak-channel-referral-agreement.pdf",
    ),
    SeedSharedContract(
        id="sc-laccis-helio-dpa-01",
        filename="helio-data-processing-addendum.pdf",
        document_type="Vendor Agreement",
        client_id="laccis-client-helio",
        shared_by="laccis-legal-01",
        shared_by_email=USER_MAP["laccis-legal-01"].email,
        message="Please confirm the sub-processor notice period and audit scope.",
        size=201420,
        status="pending_review",
        shared_at=ts(2026, 6, 5, 10, 30),
        file_slug="contracts/helio-data-processing-addendum.pdf",
    ),
)

TEMPLATE_CLAUSES: dict[str, tuple[dict, ...]] = {
    "tmpl-laccis-nda-v3": (
        _clause(
            clause_id="NDA-T-001",
            clause_type="Confidentiality",
            content_id="tmpl-nda-confidentiality",
            content="Each party shall protect Confidential Information using at least reasonable care and shall use it solely for evaluating the proposed business relationship.",
            page_number=1,
        ),
        _clause(
            clause_id="NDA-T-002",
            clause_type="Residual Knowledge",
            content_id="tmpl-nda-residuals",
            content="Nothing restricts a recipient from using information retained in unaided memory, provided no deliberate memorisation occurs.",
            page_number=2,
        ),
        _clause(
            clause_id="NDA-T-003",
            clause_type="Term and Survival",
            content_id="tmpl-nda-term",
            content="The confidentiality obligations survive for three years from disclosure, except trade secrets which remain protected for as long as they qualify as trade secrets.",
            page_number=3,
        ),
        _clause(
            clause_id="NDA-T-004",
            clause_type="Injunctive Relief",
            content_id="tmpl-nda-injunction",
            content="A disclosing party may seek equitable relief for unauthorised use or disclosure without first proving special damages.",
            page_number=4,
        ),
    ),
    "tmpl-laccis-msa-v2": (
        _clause(
            clause_id="MSA-T-001",
            clause_type="Services and Deliverables",
            content_id="tmpl-msa-services",
            content="Supplier shall provide the services described in each statement of work in accordance with the performance standards and milestones stated therein.",
            page_number=1,
        ),
        _clause(
            clause_id="MSA-T-002",
            clause_type="Fees and Payment",
            content_id="tmpl-msa-payment",
            content="Undisputed invoices are payable within thirty days of receipt. Overdue amounts accrue interest only after written notice and a ten-day cure period.",
            page_number=2,
        ),
        _clause(
            clause_id="MSA-T-003",
            clause_type="Limitation of Liability",
            content_id="tmpl-msa-liability",
            content="Neither party is liable for indirect or consequential damages and each party's aggregate liability is capped at fees paid in the preceding twelve months, excluding wilful misconduct and confidentiality breaches.",
            page_number=5,
        ),
        _clause(
            clause_id="MSA-T-004",
            clause_type="Termination",
            content_id="tmpl-msa-termination",
            content="Either party may terminate for material breach if the breach remains uncured for thirty days after written notice.",
            page_number=6,
        ),
    ),
    "tmpl-laccis-sow-v2": (
        _clause(
            clause_id="SOW-T-001",
            clause_type="Project Scope",
            content_id="tmpl-sow-scope",
            content="The supplier shall deliver the workstreams, milestones, and acceptance criteria expressly set out in this statement of work.",
            page_number=1,
        ),
        _clause(
            clause_id="SOW-T-002",
            clause_type="Change Control",
            content_id="tmpl-sow-change",
            content="Any scope change affecting cost, timeline, or deliverables requires a written change order approved by both parties.",
            page_number=2,
        ),
        _clause(
            clause_id="SOW-T-003",
            clause_type="Acceptance Testing",
            content_id="tmpl-sow-acceptance",
            content="Deliverables are deemed accepted if the customer does not reject them with documented reasons within seven business days of delivery.",
            page_number=3,
        ),
        _clause(
            clause_id="SOW-T-004",
            clause_type="Dependencies",
            content_id="tmpl-sow-dependencies",
            content="Customer dependencies, data access, and business approvals must be provided in time to avoid schedule slippage.",
            page_number=4,
        ),
    ),
    "tmpl-laccis-ra-v1": (
        _clause(
            clause_id="RA-T-001",
            clause_type="Referral Fee",
            content_id="tmpl-ra-fee",
            content="Referrer earns a referral fee only for revenue actually collected from an approved referred customer during the referral term.",
            page_number=1,
        ),
        _clause(
            clause_id="RA-T-002",
            clause_type="Non-Exclusivity",
            content_id="tmpl-ra-nonexclusive",
            content="This agreement is non-exclusive and does not prevent either party from pursuing other referral arrangements.",
            page_number=2,
        ),
        _clause(
            clause_id="RA-T-003",
            clause_type="Territory",
            content_id="tmpl-ra-territory",
            content="The referral arrangement applies only to the markets expressly listed in the commercial schedule.",
            page_number=3,
        ),
        _clause(
            clause_id="RA-T-004",
            clause_type="Audit and Reporting",
            content_id="tmpl-ra-reporting",
            content="The supplier shall provide quarterly referral fee statements and supporting calculations upon reasonable request.",
            page_number=4,
        ),
    ),
}

DOCUMENT_REVIEWS: dict[str, tuple[dict, ...]] = {
    "doc-laccis-helio-nda-01": (
        _clause(
            clause_id="NDA-C-001",
            clause_type="Confidentiality",
            content_id="doc-helio-nda-confidentiality",
            content="Recipient may use Confidential Information solely for evaluating the strategic partnership and shall restrict disclosure to personnel and advisors with a need to know.",
            page_number=1,
            risk="Medium",
            similarity_score=0.92,
            risk_category="confidentiality",
            matched_clause={
                "clause": "Confidentiality",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-nda-v3"][0]["content"],
                "document_type": "NDA",
            },
            llm_reasoning="Scope is broadly aligned with the standard NDA, but the draft permits advisor disclosure without an express onward confidentiality requirement.",
        ),
        _clause(
            clause_id="NDA-C-002",
            clause_type="Residual Knowledge",
            content_id="doc-helio-nda-residuals",
            content="Recipient may retain residual ideas, concepts, and know-how in intangible form provided no documents are copied or archived for that purpose.",
            page_number=2,
            risk="High",
            similarity_score=0.76,
            risk_category="confidentiality",
            matched_clause={
                "clause": "Residual Knowledge",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-nda-v3"][1]["content"],
                "document_type": "NDA",
            },
            llm_reasoning="Residuals language is broader than the house template and could weaken practical confidentiality protections for process-level know-how.",
        ),
        _clause(
            clause_id="NDA-C-003",
            clause_type="Term and Survival",
            content_id="doc-helio-nda-term",
            content="Confidentiality obligations continue for five years from the date of each disclosure, except personal data obligations survive for the maximum lawful period.",
            page_number=3,
            risk="Low",
            similarity_score=0.88,
            risk_category="termination",
            matched_clause={
                "clause": "Term and Survival",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-nda-v3"][2]["content"],
                "document_type": "NDA",
            },
            llm_reasoning="Longer survival is commercially acceptable here and does not materially increase supplier-side risk.",
        ),
        _clause(
            clause_id="NDA-C-004",
            clause_type="Injunctive Relief",
            content_id="doc-helio-nda-injunction",
            content="Disclosing party may seek injunctive or equitable relief for breach or threatened breach of this agreement in any court of competent jurisdiction.",
            page_number=4,
            risk="Low",
            similarity_score=0.95,
            risk_category="liability",
            matched_clause={
                "clause": "Injunctive Relief",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-nda-v3"][3]["content"],
                "document_type": "NDA",
            },
            llm_reasoning="Provision is close to standard and does not materially expand remedies beyond normal NDA practice.",
        ),
        _clause(
            clause_id="NDA-C-005",
            clause_type="Governing Law",
            content_id="doc-helio-nda-law",
            content="This agreement is governed by the laws of Singapore and disputes shall be submitted to the exclusive jurisdiction of Singapore courts.",
            page_number=5,
            risk="Medium",
            similarity_score=0.71,
            risk_category="other",
            matched_clause=None,
            llm_reasoning="No standard governing law clause was matched; the foreign forum adds negotiation overhead and enforcement cost.",
        ),
    ),
    "doc-laccis-northstar-msa-01": (
        _clause(
            clause_id="MSA-C-001",
            clause_type="Services and Deliverables",
            content_id="doc-northstar-msa-services",
            content="Supplier shall provide implementation, integration, and support services for the store rollout under mutually agreed statements of work.",
            page_number=1,
            risk="Low",
            similarity_score=0.9,
            risk_category="other",
            matched_clause={
                "clause": "Services and Deliverables",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-msa-v2"][0]["content"],
                "document_type": "MSA",
            },
            llm_reasoning="Scope language is acceptable and remains anchored to later SOWs, which limits interpretation risk.",
        ),
        _clause(
            clause_id="MSA-C-002",
            clause_type="Fees and Payment",
            content_id="doc-northstar-msa-payment",
            content="Undisputed invoices are payable within forty-five days of receipt and late-payment interest accrues at one and one-half percent per month without prior notice.",
            page_number=2,
            risk="Medium",
            similarity_score=0.81,
            risk_category="payment",
            matched_clause={
                "clause": "Fees and Payment",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-msa-v2"][1]["content"],
                "document_type": "MSA",
            },
            llm_reasoning="The customer pushes for a longer payment cycle and removes the prior-notice cure step before interest applies.",
        ),
        _clause(
            clause_id="MSA-C-003",
            clause_type="Limitation of Liability",
            content_id="doc-northstar-msa-liability",
            content="Aggregate liability is capped at all fees paid or payable under this agreement, and the consequential damages exclusion does not apply to data loss caused by negligence.",
            page_number=5,
            risk="High",
            similarity_score=0.67,
            risk_category="liability",
            matched_clause={
                "clause": "Limitation of Liability",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-msa-v2"][2]["content"],
                "document_type": "MSA",
            },
            llm_reasoning="Cap expands materially from trailing-twelve-month fees to total contract value and opens a negligence carve-out for data loss.",
        ),
        _clause(
            clause_id="MSA-C-004",
            clause_type="Termination",
            content_id="doc-northstar-msa-termination",
            content="Either party may terminate for material breach if the breach remains uncured for fifteen days after written notice.",
            page_number=6,
            risk="Medium",
            similarity_score=0.84,
            risk_category="termination",
            matched_clause={
                "clause": "Termination",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-msa-v2"][3]["content"],
                "document_type": "MSA",
            },
            llm_reasoning="Cure window is shorter than standard, which increases operational risk for non-critical breaches.",
        ),
        _clause(
            clause_id="MSA-C-005",
            clause_type="Security and Incident Response",
            content_id="doc-northstar-msa-security",
            content="Supplier shall notify customer of any confirmed security incident affecting customer data within twenty-four hours and provide daily updates until containment is complete.",
            page_number=7,
            risk="Low",
            similarity_score=0.79,
            risk_category="confidentiality",
            matched_clause=None,
            llm_reasoning="The accelerated notice timeline is operationally demanding but still manageable with current incident handling playbooks.",
        ),
    ),
    "doc-laccis-asteron-sow-01": (
        _clause(
            clause_id="SOW-C-001",
            clause_type="Project Scope",
            content_id="doc-asteron-sow-scope",
            content="Supplier shall deliver the pilot deployment across four city clusters, including data migration, UAT support, and training for regional operations teams.",
            page_number=1,
            risk="Low",
            similarity_score=0.91,
            risk_category="other",
            matched_clause={
                "clause": "Project Scope",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][0]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="Scope is defined with enough specificity to support milestone-based delivery review.",
        ),
        _clause(
            clause_id="SOW-C-002",
            clause_type="Change Control",
            content_id="doc-asteron-sow-change",
            content="Customer may request minor changes within the approved effort envelope without a formal change order, provided cumulative effort does not exceed five percent.",
            page_number=2,
            risk="Medium",
            similarity_score=0.78,
            risk_category="other",
            matched_clause={
                "clause": "Change Control",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][1]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="The no-paperwork minor-change concept can creep beyond intended scope if not carefully governed.",
        ),
        _clause(
            clause_id="SOW-C-003",
            clause_type="Acceptance Testing",
            content_id="doc-asteron-sow-acceptance",
            content="Deliverables are deemed accepted if the customer does not reject them with detailed failure reasons within five business days after delivery.",
            page_number=3,
            risk="Medium",
            similarity_score=0.86,
            risk_category="termination",
            matched_clause={
                "clause": "Acceptance Testing",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][2]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="Shortening the acceptance window is manageable but tight for a multi-site rollout and may trigger avoidable disputes.",
        ),
        _clause(
            clause_id="SOW-C-004",
            clause_type="Dependencies",
            content_id="doc-asteron-sow-dependencies",
            content="Customer shall provide site access, test data, and local infrastructure readiness no later than seven days before each deployment wave.",
            page_number=4,
            risk="Low",
            similarity_score=0.9,
            risk_category="other",
            matched_clause={
                "clause": "Dependencies",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][3]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="Dependency language is strong and aligns with delivery planning expectations.",
        ),
        _clause(
            clause_id="SOW-C-005",
            clause_type="Delay Credits",
            content_id="doc-asteron-sow-delay",
            content="If supplier misses a milestone solely due to supplier delay, customer may claim service credits equal to one percent of milestone fees per completed week of delay, capped at ten percent.",
            page_number=5,
            risk="High",
            similarity_score=0.61,
            risk_category="payment",
            matched_clause=None,
            llm_reasoning="There is no direct standard analogue and the weekly credit mechanic creates an immediate financial exposure.",
        ),
    ),
    "doc-laccis-bluepeak-ra-01": (
        _clause(
            clause_id="RA-C-001",
            clause_type="Referral Fee",
            content_id="doc-bluepeak-ra-fee",
            content="Referrer earns a fee on invoiced revenue, whether or not the customer has fully paid the related invoice, once the customer goes live.",
            page_number=1,
            risk="High",
            similarity_score=0.7,
            risk_category="payment",
            matched_clause={
                "clause": "Referral Fee",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-ra-v1"][0]["content"],
                "document_type": "RA",
            },
            llm_reasoning="Fee entitlement shifts from cash collected to invoiced revenue, which increases credit-risk exposure.",
        ),
        _clause(
            clause_id="RA-C-002",
            clause_type="Non-Exclusivity",
            content_id="doc-bluepeak-ra-nonexclusive",
            content="Supplier will not appoint another referral partner for enterprise grocery chains in the agreed territory during the term.",
            page_number=2,
            risk="High",
            similarity_score=0.63,
            risk_category="other",
            matched_clause={
                "clause": "Non-Exclusivity",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-ra-v1"][1]["content"],
                "document_type": "RA",
            },
            llm_reasoning="The customer introduces exclusivity where the standard template is expressly non-exclusive.",
        ),
        _clause(
            clause_id="RA-C-003",
            clause_type="Territory",
            content_id="doc-bluepeak-ra-territory",
            content="The referral arrangement applies to India, Sri Lanka, and Bangladesh for modern trade retail customers.",
            page_number=3,
            risk="Medium",
            similarity_score=0.82,
            risk_category="other",
            matched_clause={
                "clause": "Territory",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-ra-v1"][2]["content"],
                "document_type": "RA",
            },
            llm_reasoning="Expanded geography is commercially manageable but should be aligned with channel coverage assumptions.",
        ),
        _clause(
            clause_id="RA-C-004",
            clause_type="Audit and Reporting",
            content_id="doc-bluepeak-ra-reporting",
            content="Supplier shall provide a monthly customer pipeline report and allow the referrer to review calculation back-up on ten business days' notice.",
            page_number=4,
            risk="Low",
            similarity_score=0.89,
            risk_category="other",
            matched_clause={
                "clause": "Audit and Reporting",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-ra-v1"][3]["content"],
                "document_type": "RA",
            },
            llm_reasoning="Reporting frequency is higher but still operationally feasible.",
        ),
    ),
    "doc-laccis-helio-vendor-01": (
        _clause(
            clause_id="DPA-C-001",
            clause_type="Processing Instructions",
            content_id="doc-helio-dpa-processing",
            content="Supplier shall process personal data only on documented instructions from Helio and solely for delivering the contracted analytics services.",
            page_number=1,
            risk="Low",
            similarity_score=0.8,
            risk_category="confidentiality",
            matched_clause=None,
            llm_reasoning="Instruction scope is disciplined and aligns with standard processor obligations.",
        ),
        _clause(
            clause_id="DPA-C-002",
            clause_type="Sub-processors",
            content_id="doc-helio-dpa-subprocessors",
            content="Supplier may appoint sub-processors on fifteen days' prior notice and shall remain liable for their compliance with equivalent obligations.",
            page_number=2,
            risk="Medium",
            similarity_score=0.74,
            risk_category="confidentiality",
            matched_clause=None,
            llm_reasoning="Notice period is shorter than some customer positions but still balanced if an objection right exists elsewhere.",
        ),
        _clause(
            clause_id="DPA-C-003",
            clause_type="Audit Rights",
            content_id="doc-helio-dpa-audit",
            content="Customer may conduct one audit per year on reasonable notice, relying first on current third-party audit reports where available.",
            page_number=3,
            risk="Low",
            similarity_score=0.77,
            risk_category="other",
            matched_clause=None,
            llm_reasoning="Audit mechanics are controlled and commercially standard.",
        ),
        _clause(
            clause_id="DPA-C-004",
            clause_type="Incident Notification",
            content_id="doc-helio-dpa-incident",
            content="Supplier shall notify customer without undue delay and in any event within twenty-four hours after confirming a personal data breach.",
            page_number=4,
            risk="Medium",
            similarity_score=0.83,
            risk_category="confidentiality",
            matched_clause=None,
            llm_reasoning="The timeline is aggressive but still achievable with established incident triage.",
        ),
        _clause(
            clause_id="DPA-C-005",
            clause_type="Data Return and Deletion",
            content_id="doc-helio-dpa-return",
            content="Upon termination, supplier shall return or securely delete personal data within sixty days unless retention is required by applicable law.",
            page_number=5,
            risk="Low",
            similarity_score=0.84,
            risk_category="termination",
            matched_clause=None,
            llm_reasoning="Deletion timeline is well within normal enterprise DPA expectations.",
        ),
    ),
    "doc-laccis-northstar-sow-02": (
        _clause(
            clause_id="SOW-C-101",
            clause_type="Project Scope",
            content_id="doc-northstar-sow2-scope",
            content="Supplier shall execute the second-wave store rollout for West and Central India, including hardware coordination, cutover planning, and post-go-live support.",
            page_number=1,
            risk="Low",
            similarity_score=0.88,
            risk_category="other",
            matched_clause={
                "clause": "Project Scope",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][0]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="Scope is concrete and consistent with the template structure.",
        ),
        _clause(
            clause_id="SOW-C-102",
            clause_type="Change Control",
            content_id="doc-northstar-sow2-change",
            content="Urgent store-opening changes requested inside a deployment week may be implemented first and documented in a retrospective change note within three business days.",
            page_number=2,
            risk="Medium",
            similarity_score=0.73,
            risk_category="other",
            matched_clause={
                "clause": "Change Control",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][1]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="Retrospective documentation weakens change discipline and should stay narrow.",
        ),
        _clause(
            clause_id="SOW-C-103",
            clause_type="Acceptance Testing",
            content_id="doc-northstar-sow2-acceptance",
            content="Milestones are deemed accepted if Northstar does not issue a rejection notice with reproducible defects within seven business days after demonstration.",
            page_number=3,
            risk="Low",
            similarity_score=0.9,
            risk_category="termination",
            matched_clause={
                "clause": "Acceptance Testing",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][2]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="This tracks the standard position closely.",
        ),
        _clause(
            clause_id="SOW-C-104",
            clause_type="Dependencies",
            content_id="doc-northstar-sow2-dependencies",
            content="Customer shall provide store access windows, local network details, and sign-off owners in the schedule annexure before each deployment wave.",
            page_number=4,
            risk="Low",
            similarity_score=0.87,
            risk_category="other",
            matched_clause={
                "clause": "Dependencies",
                "content": TEMPLATE_CLAUSES["tmpl-laccis-sow-v2"][3]["content"],
                "document_type": "SOW",
            },
            llm_reasoning="Dependency allocation is healthy and supports timeline accountability.",
        ),
        _clause(
            clause_id="SOW-C-105",
            clause_type="Transition Support",
            content_id="doc-northstar-sow2-transition",
            content="Supplier shall provide ten business days of transition support at no added charge after each regional rollout sign-off.",
            page_number=5,
            risk="Medium",
            similarity_score=0.7,
            risk_category="other",
            matched_clause=None,
            llm_reasoning="Free transition support is acceptable if kept narrow and time-boxed, but it is outside the base template.",
        ),
    ),
}

EDITED_CLAUSES: tuple[dict, ...] = (
    {
        "content_id": "doc-helio-nda-residuals",
        "original_clause": DOCUMENT_REVIEWS["doc-laccis-helio-nda-01"][1]["content"],
        "edited_clause": "Recipient may retain residual ideas and know-how in unaided memory only where no trade secrets are intentionally memorised and no confidential source material is retained for later reconstruction.",
        "comment": "We need the residuals carve-out narrowed before sharing this with business stakeholders.",
    },
    {
        "content_id": "doc-northstar-msa-liability",
        "original_clause": DOCUMENT_REVIEWS["doc-laccis-northstar-msa-01"][2]["content"],
        "edited_clause": "Aggregate liability is capped at fees paid in the preceding twelve months, with no inclusion of unbilled future fees, and the negligence carve-out is limited to wilful misconduct and data-protection law violations.",
        "comment": "Accepted legal markup after the April commercial review.",
    },
)

SUGGESTIONS: tuple[dict, ...] = (
    {
        "id": "sug-laccis-helio-001",
        "document_id": "doc-laccis-helio-nda-01",
        "content_id": "doc-helio-nda-residuals",
        "clause_id": "NDA-C-002",
        "clause": "Residual Knowledge",
        "content": DOCUMENT_REVIEWS["doc-laccis-helio-nda-01"][1]["content"],
        "page_number": 2,
        "document": "NDA",
        "change_type": "replace",
        "original_text": DOCUMENT_REVIEWS["doc-laccis-helio-nda-01"][1]["content"],
        "suggested_text": "Recipient may retain residual ideas and know-how in unaided memory only where no trade secrets are intentionally memorised and no confidential source material is retained for later reconstruction.",
        "author": "Sana Merchant",
        "timestamp": ts(2026, 1, 22, 15, 15),
        "status": "accepted",
        "reject_reason": None,
    },
    {
        "id": "sug-laccis-helio-002",
        "document_id": "doc-laccis-helio-nda-01",
        "content_id": "doc-helio-nda-law",
        "clause_id": "NDA-C-005",
        "clause": "Governing Law",
        "content": DOCUMENT_REVIEWS["doc-laccis-helio-nda-01"][4]["content"],
        "page_number": 5,
        "document": "NDA",
        "change_type": "replace",
        "original_text": DOCUMENT_REVIEWS["doc-laccis-helio-nda-01"][4]["content"],
        "suggested_text": "This agreement is governed by the laws of Karnataka, India and courts in Bengaluru shall have exclusive jurisdiction.",
        "author": "Naveen Rao",
        "timestamp": ts(2026, 1, 22, 16, 10),
        "status": "pending",
        "reject_reason": None,
    },
    {
        "id": "sug-laccis-northstar-001",
        "document_id": "doc-laccis-northstar-msa-01",
        "content_id": "doc-northstar-msa-liability",
        "clause_id": "MSA-C-003",
        "clause": "Limitation of Liability",
        "content": DOCUMENT_REVIEWS["doc-laccis-northstar-msa-01"][2]["content"],
        "page_number": 5,
        "document": "MSA",
        "change_type": "replace",
        "original_text": DOCUMENT_REVIEWS["doc-laccis-northstar-msa-01"][2]["content"],
        "suggested_text": "Aggregate liability is capped at fees paid in the preceding twelve months, with no inclusion of unbilled future fees, and the negligence carve-out is limited to wilful misconduct and statutory data-protection liability.",
        "author": "Aditi Krishnan",
        "timestamp": ts(2026, 2, 24, 11, 0),
        "status": "accepted",
        "reject_reason": None,
    },
    {
        "id": "sug-laccis-asteron-001",
        "document_id": "doc-laccis-asteron-sow-01",
        "content_id": "doc-asteron-sow-delay",
        "clause_id": "SOW-C-005",
        "clause": "Delay Credits",
        "content": DOCUMENT_REVIEWS["doc-laccis-asteron-sow-01"][4]["content"],
        "page_number": 5,
        "document": "SOW",
        "change_type": "replace",
        "original_text": DOCUMENT_REVIEWS["doc-laccis-asteron-sow-01"][4]["content"],
        "suggested_text": "If supplier misses a milestone solely due to supplier delay, customer may escalate for a recovery plan; service credits apply only after a missed remediation milestone and are capped at five percent of milestone fees.",
        "author": "Sana Merchant",
        "timestamp": ts(2026, 4, 10, 17, 40),
        "status": "pending",
        "reject_reason": None,
    },
    {
        "id": "sug-laccis-bluepeak-001",
        "document_id": "doc-laccis-bluepeak-ra-01",
        "content_id": "doc-bluepeak-ra-nonexclusive",
        "clause_id": "RA-C-002",
        "clause": "Non-Exclusivity",
        "content": DOCUMENT_REVIEWS["doc-laccis-bluepeak-ra-01"][1]["content"],
        "page_number": 2,
        "document": "RA",
        "change_type": "replace",
        "original_text": DOCUMENT_REVIEWS["doc-laccis-bluepeak-ra-01"][1]["content"],
        "suggested_text": "This agreement is non-exclusive and does not prevent either party from appointing other referral partners.",
        "author": "Naveen Rao",
        "timestamp": ts(2026, 5, 8, 12, 50),
        "status": "rejected",
        "reject_reason": "BluePeak insisted on territory exclusivity as a precondition for the launch campaign, so business asked legal to hold the issue for commercial escalation.",
    },
    {
        "id": "sug-laccis-northstar-sow-001",
        "document_id": "doc-laccis-northstar-sow-02",
        "content_id": "doc-northstar-sow2-transition",
        "clause_id": "SOW-C-105",
        "clause": "Transition Support",
        "content": DOCUMENT_REVIEWS["doc-laccis-northstar-sow-02"][4]["content"],
        "page_number": 5,
        "document": "SOW",
        "change_type": "replace",
        "original_text": DOCUMENT_REVIEWS["doc-laccis-northstar-sow-02"][4]["content"],
        "suggested_text": "Supplier shall provide five business days of transition support at no added charge after each regional rollout sign-off, after which support will be billed under the managed support schedule.",
        "author": "Aditi Krishnan",
        "timestamp": ts(2026, 8, 4, 14, 25),
        "status": "pending",
        "reject_reason": None,
    },
)

CLAUSE_COMMENTS: tuple[dict, ...] = (
    {
        "id": "cmt-laccis-helio-001",
        "document_id": "doc-laccis-helio-nda-01",
        "content_id": "doc-helio-nda-residuals",
        "author": "Sana Merchant",
        "author_id": "laccis-legal-02",
        "text": "This is the clause most likely to surprise security review. We should tighten it before business signs off.",
        "created_at": ts(2026, 1, 22, 15, 35),
    },
    {
        "id": "cmt-laccis-helio-002",
        "document_id": "doc-laccis-helio-nda-01",
        "content_id": "doc-helio-nda-law",
        "author": "Naveen Rao",
        "author_id": "laccis-legal-01",
        "text": "Singapore law is not a deal-breaker, but Bengaluru would be cleaner given the delivery team and enforcement cost.",
        "created_at": ts(2026, 1, 22, 16, 5),
    },
    {
        "id": "cmt-laccis-northstar-001",
        "document_id": "doc-laccis-northstar-msa-01",
        "content_id": "doc-northstar-msa-liability",
        "author": "Aditi Krishnan",
        "author_id": "laccis-admin-01",
        "text": "Commercial agreed to some movement on the cap, but not to total contract value. Keep the next redline tight.",
        "created_at": ts(2026, 2, 24, 11, 10),
    },
    {
        "id": "cmt-laccis-asteron-001",
        "document_id": "doc-laccis-asteron-sow-01",
        "content_id": "doc-asteron-sow-delay",
        "author": "Sana Merchant",
        "author_id": "laccis-legal-02",
        "text": "Service credits here should be a second-order remedy after a recovery plan, not an immediate weekly deduction.",
        "created_at": ts(2026, 4, 10, 17, 45),
    },
    {
        "id": "cmt-laccis-bluepeak-001",
        "document_id": "doc-laccis-bluepeak-ra-01",
        "content_id": "doc-bluepeak-ra-fee",
        "author": "Naveen Rao",
        "author_id": "laccis-legal-01",
        "text": "Revenue should remain cash-collected based. Invoiced-revenue credit risk is not acceptable for this channel model.",
        "created_at": ts(2026, 5, 8, 12, 35),
    },
    {
        "id": "cmt-laccis-bluepeak-002",
        "document_id": "doc-laccis-bluepeak-ra-01",
        "content_id": "doc-bluepeak-ra-nonexclusive",
        "author": "Aditi Krishnan",
        "author_id": "laccis-admin-01",
        "text": "Business wants legal to hold position for now and escalate exclusivity to the regional sales lead.",
        "created_at": ts(2026, 5, 8, 13, 0),
    },
    {
        "id": "cmt-laccis-dpa-001",
        "document_id": "doc-laccis-helio-vendor-01",
        "content_id": "doc-helio-dpa-subprocessors",
        "author": "Naveen Rao",
        "author_id": "laccis-legal-01",
        "text": "Fifteen days is workable if objections are limited to reasonable security or regulatory grounds.",
        "created_at": ts(2026, 6, 13, 10, 20),
    },
    {
        "id": "cmt-laccis-sow2-001",
        "document_id": "doc-laccis-northstar-sow-02",
        "content_id": "doc-northstar-sow2-transition",
        "author": "Aditi Krishnan",
        "author_id": "laccis-admin-01",
        "text": "The free transition-support tail should be narrower or linked to a defined hypercare plan.",
        "created_at": ts(2026, 8, 4, 14, 30),
    },
)

MESSAGES: tuple[dict, ...] = (
    {
        "id": "msg-laccis-001",
        "sender_id": "laccis-legal-01",
        "recipient_id": "laccis-client-helio",
        "content": "We uploaded the revised NDA with a narrower residuals clause. Please review the governing-law fallback as well.",
        "timestamp": ts(2026, 1, 22, 16, 20),
    },
    {
        "id": "msg-laccis-002",
        "sender_id": "laccis-client-helio",
        "recipient_id": "laccis-legal-01",
        "content": "Understood. We are okay with the residuals tightening and will revert on forum language after internal review tomorrow.",
        "timestamp": ts(2026, 1, 22, 17, 10),
    },
    {
        "id": "msg-laccis-003",
        "sender_id": "laccis-admin-01",
        "recipient_id": "laccis-client-northstar",
        "content": "We accepted the revised commercial position but still need the liability cap tied to trailing twelve-month fees.",
        "timestamp": ts(2026, 2, 24, 11, 25),
    },
    {
        "id": "msg-laccis-004",
        "sender_id": "laccis-client-northstar",
        "recipient_id": "laccis-admin-01",
        "content": "Finance asked for the broader cap because this rollout spans multiple regions. We can discuss a compromise on the negligence carve-out.",
        "timestamp": ts(2026, 2, 24, 12, 5),
    },
    {
        "id": "msg-laccis-005",
        "sender_id": "laccis-legal-02",
        "recipient_id": "laccis-client-asteron",
        "content": "We flagged the delay-credit clause as the main redline item. The rest of the SOW is mostly aligned.",
        "timestamp": ts(2026, 4, 10, 18, 0),
    },
    {
        "id": "msg-laccis-006",
        "sender_id": "laccis-client-bluepeak",
        "recipient_id": "laccis-legal-01",
        "content": "The exclusivity ask is commercial, but our distribution team says it is necessary for launch commitment.",
        "timestamp": ts(2026, 5, 8, 13, 20),
    },
    {
        "id": "msg-laccis-007",
        "sender_id": "laccis-legal-01",
        "recipient_id": "laccis-client-bluepeak",
        "content": "Understood. We have escalated that point internally, but cash-collected fee language should remain non-negotiable.",
        "timestamp": ts(2026, 5, 8, 13, 40),
    },
    {
        "id": "msg-laccis-008",
        "sender_id": "laccis-legal-01",
        "recipient_id": "laccis-client-helio",
        "content": "For the DPA, the audit-rights clause looks acceptable. We may only ask for a longer sub-processor notice period if procurement insists.",
        "timestamp": ts(2026, 6, 13, 10, 35),
    },
)

ACTIVITIES: tuple[dict, ...] = (
    {
        "id": "act-laccis-001",
        "user_id": "laccis-admin-01",
        "client_id": "admin",
        "action": "Uploaded standard template",
        "details": "Type: NDA",
        "timestamp": ts(2026, 1, 6, 16, 5),
    },
    {
        "id": "act-laccis-002",
        "user_id": "laccis-legal-01",
        "client_id": "admin",
        "action": "Uploaded standard template",
        "details": "Type: MSA",
        "timestamp": ts(2026, 1, 11, 15, 20),
    },
    {
        "id": "act-laccis-003",
        "user_id": "laccis-legal-02",
        "client_id": "admin",
        "action": "Uploaded standard template",
        "details": "Type: SOW",
        "timestamp": ts(2026, 2, 3, 13, 30),
    },
    {
        "id": "act-laccis-004",
        "user_id": "laccis-admin-01",
        "client_id": "admin",
        "action": "Uploaded standard template",
        "details": "Type: RA",
        "timestamp": ts(2026, 2, 9, 10, 20),
    },
    {
        "id": "act-laccis-005",
        "user_id": "laccis-legal-01",
        "client_id": "laccis-client-helio",
        "action": "Shared contract",
        "details": "NDA: helio-onboarding-nda-for-signature.pdf",
        "timestamp": ts(2026, 1, 16, 10, 10),
    },
    {
        "id": "act-laccis-006",
        "user_id": "laccis-client-helio",
        "client_id": "laccis-client-helio",
        "action": "Accepted contract",
        "details": "Accepted shared contract: helio-onboarding-nda-for-signature.pdf",
        "timestamp": ts(2026, 1, 17, 9, 5),
    },
    {
        "id": "act-laccis-007",
        "user_id": "laccis-client-helio",
        "client_id": "laccis-client-helio",
        "action": "Uploaded document",
        "details": "Document: helio-health-mutual-nda-redline-jan-2026.pdf (NDA)",
        "timestamp": ts(2026, 1, 20, 11, 10),
    },
    {
        "id": "act-laccis-008",
        "user_id": "laccis-admin-01",
        "client_id": "laccis-client-northstar",
        "action": "Shared contract",
        "details": "MSA: northstar-managed-services-master-v2.pdf",
        "timestamp": ts(2026, 2, 10, 17, 15),
    },
    {
        "id": "act-laccis-009",
        "user_id": "laccis-client-northstar",
        "client_id": "laccis-client-northstar",
        "action": "Accepted contract",
        "details": "Accepted shared contract: northstar-managed-services-master-v2.pdf",
        "timestamp": ts(2026, 2, 14, 12, 5),
    },
    {
        "id": "act-laccis-010",
        "user_id": "laccis-admin-01",
        "client_id": "laccis-admin-01",
        "action": "Confirmed deal",
        "details": "Deal confirmed: northstar-managed-services-master-v2.pdf",
        "timestamp": ts(2026, 2, 15, 9, 30),
    },
    {
        "id": "act-laccis-011",
        "user_id": "laccis-client-northstar",
        "client_id": "laccis-client-northstar",
        "action": "Uploaded document",
        "details": "Document: northstar-retail-master-services-redline-feb-2026.pdf (MSA)",
        "timestamp": ts(2026, 2, 19, 12, 35),
    },
    {
        "id": "act-laccis-012",
        "user_id": "laccis-legal-02",
        "client_id": "laccis-client-asteron",
        "action": "Shared contract",
        "details": "SOW: asteron-phase-one-rollout-sow.pdf",
        "timestamp": ts(2026, 4, 1, 11, 25),
    },
    {
        "id": "act-laccis-013",
        "user_id": "laccis-client-asteron",
        "client_id": "laccis-client-asteron",
        "action": "Uploaded document",
        "details": "Document: asteron-mobility-rollout-sow-redline-apr-2026.pdf (SOW)",
        "timestamp": ts(2026, 4, 9, 15, 50),
    },
    {
        "id": "act-laccis-014",
        "user_id": "laccis-admin-01",
        "client_id": "laccis-client-bluepeak",
        "action": "Shared contract",
        "details": "RA: bluepeak-channel-referral-agreement.pdf",
        "timestamp": ts(2026, 5, 3, 16, 15),
    },
    {
        "id": "act-laccis-015",
        "user_id": "laccis-client-bluepeak",
        "client_id": "laccis-client-bluepeak",
        "action": "Uploaded document",
        "details": "Document: bluepeak-foods-referral-agreement-redline-may-2026.pdf (RA)",
        "timestamp": ts(2026, 5, 7, 9, 30),
    },
    {
        "id": "act-laccis-016",
        "user_id": "laccis-admin-01",
        "client_id": "laccis-client-bluepeak",
        "action": "Rejected contract",
        "details": "Rejected shared contract: bluepeak-channel-referral-agreement.pdf",
        "timestamp": ts(2026, 5, 12, 17, 0),
    },
    {
        "id": "act-laccis-017",
        "user_id": "laccis-client-helio",
        "client_id": "laccis-client-helio",
        "action": "Uploaded document",
        "details": "Document: helio-health-vendor-dpa-june-2026.pdf (Vendor Agreement)",
        "timestamp": ts(2026, 6, 12, 14, 55),
    },
    {
        "id": "act-laccis-018",
        "user_id": "laccis-client-northstar",
        "client_id": "laccis-client-northstar",
        "action": "Uploaded document",
        "details": "Document: northstar-retail-store-rollout-sow-aug-2026.pdf (SOW)",
        "timestamp": ts(2026, 8, 3, 13, 40),
    },
)

EXTRA_CLIENT_SPECS: tuple[tuple[str, str, str], ...] = (
    ("solaris-medtech", "Solaris Medtech", "legal@solarismedtech.com"),
    ("veridian-logistics", "Veridian Logistics", "contracts@veridianlogistics.com"),
    ("cedar-analytics", "Cedar Analytics", "legal@cedaranalytics.com"),
    ("lumen-hospitality", "Lumen Hospitality Group", "legal@lumenhospitality.com"),
    ("granite-cloud", "Granite Cloud Systems", "contracts@granitecloudsystems.com"),
    ("orchid-life", "Orchid Life Sciences", "legal@orchidlifesciences.com"),
    ("quayside-commerce", "Quayside Commerce", "compliance@quaysidecommerce.com"),
    ("atlas-industrial", "Atlas Industrial Components", "legal@atlasindustrial.com"),
    ("meridian-education", "Meridian Education Services", "contracts@meridianeducation.com"),
    ("riverbend-energy", "Riverbend Energy", "legal@riverbendenergy.com"),
    ("altair-payments", "Altair Payments", "legal@altairpayments.com"),
    ("summitcare-health", "SummitCare Health", "contracts@summitcarehealth.com"),
    ("harborwave-mobility", "HarborWave Mobility", "legal@harborwavemobility.com"),
    ("cobalt-manufacturing", "Cobalt Manufacturing", "legal@cobaltmanufacturing.com"),
    ("pinecrest-retail", "Pinecrest Retail Group", "contracts@pinecrestretail.com"),
)

EXTRA_DOC_TYPE_SEQUENCE: tuple[str, ...] = (
    "NDA",
    "MSA",
    "SOW",
    "RA",
    "Vendor Agreement",
    "SOW",
    "MSA",
    "NDA",
)

EXTRA_DOC_STATUS_SEQUENCE: tuple[str, ...] = (
    "uploaded",
    "approved",
    "pending",
    "rejected",
    "uploaded",
    "approved",
    "pending",
    "uploaded",
)

EXTRA_SHARED_TYPE_SEQUENCE: tuple[str, ...] = ("NDA", "MSA", "SOW", "Vendor Agreement")
EXTRA_SHARED_STATUS_SEQUENCE: tuple[str, ...] = (
    "accepted",
    "admin_confirmed",
    "pending_review",
    "rejected",
)

CLAUSE_ARCHETYPES: dict[str, tuple[dict[str, str], ...]] = {
    "NDA": (
        {
            "suffix": "confidentiality",
            "clause_type": "Confidentiality",
            "risk": "Medium",
            "risk_category": "confidentiality",
            "content": "{org} may use Confidential Information solely to evaluate the proposed partnership and may disclose it to advisers subject to equivalent confidentiality obligations.",
        },
        {
            "suffix": "residuals",
            "clause_type": "Residual Knowledge",
            "risk": "High",
            "risk_category": "confidentiality",
            "content": "Recipient may retain generalized know-how in unaided memory, provided no source material is archived for later reconstruction and no deliberate memorisation occurs.",
        },
        {
            "suffix": "term",
            "clause_type": "Term and Survival",
            "risk": "Low",
            "risk_category": "termination",
            "content": "Confidentiality obligations survive four years from each disclosure, while trade secrets remain protected for as long as they qualify under applicable law.",
        },
        {
            "suffix": "injunctive",
            "clause_type": "Injunctive Relief",
            "risk": "Low",
            "risk_category": "liability",
            "content": "The disclosing party may seek injunctive relief for actual or threatened misuse of Confidential Information without first proving special damages.",
        },
        {
            "suffix": "law",
            "clause_type": "Governing Law",
            "risk": "Medium",
            "risk_category": "other",
            "content": "This agreement is governed by the laws of Maharashtra, India and disputes shall be heard exclusively in Mumbai courts.",
        },
    ),
    "MSA": (
        {
            "suffix": "services",
            "clause_type": "Services and Deliverables",
            "risk": "Low",
            "risk_category": "other",
            "content": "Supplier shall provide implementation, support, and advisory services for {org} under mutually agreed statements of work and defined performance standards.",
        },
        {
            "suffix": "payment",
            "clause_type": "Fees and Payment",
            "risk": "Medium",
            "risk_category": "payment",
            "content": "Undisputed invoices are payable within forty-five days of receipt, and late-payment interest accrues only after written notice and a short cure period.",
        },
        {
            "suffix": "liability",
            "clause_type": "Limitation of Liability",
            "risk": "High",
            "risk_category": "liability",
            "content": "Aggregate liability is capped at fees paid or payable in the prior twelve months, excluding wilful misconduct, confidentiality breaches, and mandatory statutory liability.",
        },
        {
            "suffix": "termination",
            "clause_type": "Termination",
            "risk": "Medium",
            "risk_category": "termination",
            "content": "Either party may terminate for material breach if the breach remains uncured for fifteen days after written notice.",
        },
        {
            "suffix": "security",
            "clause_type": "Security and Incident Response",
            "risk": "Low",
            "risk_category": "confidentiality",
            "content": "Supplier shall notify {org} of any confirmed security incident affecting customer data within twenty-four hours and provide periodic remediation updates.",
        },
    ),
    "SOW": (
        {
            "suffix": "scope",
            "clause_type": "Project Scope",
            "risk": "Low",
            "risk_category": "other",
            "content": "Supplier shall deliver the agreed rollout workstreams for {org}, including implementation planning, UAT support, and post-go-live stabilisation activities.",
        },
        {
            "suffix": "change",
            "clause_type": "Change Control",
            "risk": "Medium",
            "risk_category": "other",
            "content": "Changes affecting cost, timeline, or deliverables require written approval, except tightly scoped urgent fixes that may be documented in a retrospective change note within three business days.",
        },
        {
            "suffix": "acceptance",
            "clause_type": "Acceptance Testing",
            "risk": "Medium",
            "risk_category": "termination",
            "content": "Deliverables are deemed accepted if {org} does not reject them with reproducible defects within seven business days after demonstration or delivery.",
        },
        {
            "suffix": "dependencies",
            "clause_type": "Dependencies",
            "risk": "Low",
            "risk_category": "other",
            "content": "{org} shall provide site access, business approvers, network readiness, and required data inputs before each deployment wave to avoid schedule slippage.",
        },
        {
            "suffix": "delay",
            "clause_type": "Delay Credits",
            "risk": "High",
            "risk_category": "payment",
            "content": "If supplier misses a committed milestone solely due to supplier delay, {org} may request a recovery plan and claim limited service credits only after a missed remediation milestone.",
        },
    ),
    "RA": (
        {
            "suffix": "fee",
            "clause_type": "Referral Fee",
            "risk": "High",
            "risk_category": "payment",
            "content": "Referrer earns a fee on revenue collected from approved referred customers, with any expansion to invoiced-but-unpaid revenue requiring explicit commercial approval.",
        },
        {
            "suffix": "nonexclusive",
            "clause_type": "Non-Exclusivity",
            "risk": "High",
            "risk_category": "other",
            "content": "This agreement remains non-exclusive unless {org} and supplier agree a limited market carve-out in the commercial schedule.",
        },
        {
            "suffix": "territory",
            "clause_type": "Territory",
            "risk": "Medium",
            "risk_category": "other",
            "content": "The referral arrangement applies only to the markets and customer segments listed in the current referral schedule for {org}.",
        },
        {
            "suffix": "reporting",
            "clause_type": "Audit and Reporting",
            "risk": "Low",
            "risk_category": "other",
            "content": "Supplier shall provide periodic referral-fee statements and supporting calculations to {org} on reasonable request.",
        },
        {
            "suffix": "term",
            "clause_type": "Termination",
            "risk": "Medium",
            "risk_category": "termination",
            "content": "Either party may terminate the referral arrangement on thirty days' notice, with accrued fee rights preserved for approved active opportunities.",
        },
    ),
    "Vendor Agreement": (
        {
            "suffix": "processing",
            "clause_type": "Processing Instructions",
            "risk": "Low",
            "risk_category": "confidentiality",
            "content": "Supplier shall process personal data only on documented instructions from {org} and solely for delivering the contracted services.",
        },
        {
            "suffix": "subprocessors",
            "clause_type": "Sub-processors",
            "risk": "Medium",
            "risk_category": "confidentiality",
            "content": "Supplier may appoint sub-processors on fifteen days' prior notice and remains fully responsible for equivalent downstream obligations.",
        },
        {
            "suffix": "audit",
            "clause_type": "Audit Rights",
            "risk": "Low",
            "risk_category": "other",
            "content": "{org} may perform one audit per year on reasonable notice, relying first on current third-party assurance reports where available.",
        },
        {
            "suffix": "incident",
            "clause_type": "Incident Notification",
            "risk": "Medium",
            "risk_category": "confidentiality",
            "content": "Supplier shall notify {org} without undue delay and in any event within twenty-four hours of confirming a material security or privacy incident.",
        },
        {
            "suffix": "return",
            "clause_type": "Data Return and Deletion",
            "risk": "Low",
            "risk_category": "termination",
            "content": "Upon termination, supplier shall return or securely delete in-scope personal data within sixty days unless retention is required by law.",
        },
    ),
}


def _template_match(doc_type: str, clause_type: str) -> dict | None:
    template_type = "RA" if doc_type == "RA" else doc_type
    if template_type not in {"NDA", "MSA", "SOW", "RA"}:
        return None
    template_id = {
        "NDA": "tmpl-laccis-nda-v3",
        "MSA": "tmpl-laccis-msa-v2",
        "SOW": "tmpl-laccis-sow-v2",
        "RA": "tmpl-laccis-ra-v1",
    }[template_type]
    for clause in TEMPLATE_CLAUSES[template_id]:
        if clause["clause_type"] == clause_type:
            return {
                "clause": clause["clause_type"],
                "content": clause["content"],
                "document_type": template_type,
            }
    return None


def _build_review_rows(document_id: str, doc_type: str, org_name: str, variant_idx: int) -> tuple[dict, ...]:
    rows = []
    for clause_idx, blueprint in enumerate(CLAUSE_ARCHETYPES[doc_type]):
        content_id = f"{document_id}-{blueprint['suffix']}"
        similarity = round(0.68 + (((variant_idx * 3) + clause_idx) % 25) / 100, 2)
        reasoning = (
            f"{blueprint['clause_type']} language for {org_name} is treated as {blueprint['risk'].lower()} risk "
            f"because it materially affects the negotiation position for this {doc_type.lower()} cycle."
        )
        rows.append(
            _clause(
                clause_id=f"{doc_type[:3].upper()}-X-{variant_idx:03d}-{clause_idx + 1:02d}",
                clause_type=blueprint["clause_type"],
                content_id=content_id,
                content=blueprint["content"].format(org=org_name),
                page_number=clause_idx + 1,
                risk=blueprint["risk"],
                similarity_score=similarity,
                matched_clause=_template_match(doc_type, blueprint["clause_type"]),
                llm_reasoning=reasoning,
                risk_category=blueprint["risk_category"],
            )
        )
    return tuple(rows)


def _build_extra_seed() -> dict[str, tuple]:
    extra_users: list[SeedUser] = []
    extra_documents: list[SeedDocument] = []
    extra_reviews: dict[str, tuple[dict, ...]] = {}
    extra_shared: list[SeedSharedContract] = []
    extra_suggestions: list[dict] = []
    extra_comments: list[dict] = []
    extra_messages: list[dict] = []
    extra_activities: list[dict] = []
    extra_edits: list[dict] = []

    for client_idx, (slug, org_name, email) in enumerate(EXTRA_CLIENT_SPECS, start=1):
        client_id = f"laccis-client-{slug}"
        extra_users.append(
            SeedUser(
                id=client_id,
                name=org_name,
                email=email,
                role="client",
                password_hash="LACCIS-DEMO-CLIENT",
                created_at=ts(2026, ((client_idx - 1) % 12) + 1, 5 + (client_idx % 18), 10, 15),
                nda_accepted=client_idx % 4 in (1, 2),
                nda_rejected=client_idx % 4 == 0,
            )
        )

        for doc_idx, doc_type in enumerate(EXTRA_DOC_TYPE_SEQUENCE, start=1):
            status = EXTRA_DOC_STATUS_SEQUENCE[(client_idx + doc_idx - 2) % len(EXTRA_DOC_STATUS_SEQUENCE)]
            month = ((client_idx + doc_idx - 2) % 12) + 1
            day = 3 + ((client_idx * 2 + doc_idx * 3) % 24)
            document_id = f"doc-{slug}-{doc_idx:02d}"
            file_stub = doc_type.lower().replace(" ", "-")
            filename = f"{slug}-{file_stub}-cycle-{doc_idx:02d}-2026.pdf"
            uploaded_at = ts(2026, month, day, 9 + (doc_idx % 6), 10)
            is_finalized = status == "approved" and doc_idx in (2, 6)
            client_marked_final = status == "uploaded" and doc_idx in (5, 8)

            extra_documents.append(
                SeedDocument(
                    id=document_id,
                    filename=filename,
                    document_type=doc_type,
                    user_id=client_id,
                    user_email=email,
                    user_role="client",
                    size=0,
                    status=status,
                    shared_with=LEGAL_SHARE,
                    uploaded_at=uploaded_at,
                    file_slug=f"documents/{filename}",
                    is_finalized=is_finalized,
                    client_marked_final=client_marked_final,
                )
            )

            review_rows = _build_review_rows(document_id, doc_type, org_name, (client_idx * 10) + doc_idx)
            extra_reviews[document_id] = review_rows

            risky_one = review_rows[1]
            risky_two = review_rows[-1]
            suggestion_status_a = "accepted" if status == "approved" else "pending"
            suggestion_status_b = "rejected" if status == "rejected" else "pending"
            suggested_text_a = risky_one["content"].replace(
                "fifteen days",
                "thirty days",
            ).replace(
                "invoiced-but-unpaid",
                "cash-collected",
            )
            suggested_text_b = risky_two["content"].replace(
                "Mumbai courts",
                "Bengaluru courts",
            ).replace(
                "twenty-four hours",
                "thirty-six hours",
            )

            extra_suggestions.append(
                {
                    "id": f"sug-{slug}-{doc_idx:02d}-a",
                    "document_id": document_id,
                    "content_id": risky_one["content_id"],
                    "clause_id": risky_one["clause_id"],
                    "clause": risky_one["clause_type"],
                    "content": risky_one["content"],
                    "page_number": risky_one["page_number"],
                    "document": doc_type,
                    "change_type": "replace",
                    "original_text": risky_one["content"],
                    "suggested_text": suggested_text_a,
                    "author": "Sana Merchant" if doc_idx % 2 else "Naveen Rao",
                    "timestamp": uploaded_at,
                    "status": suggestion_status_a,
                    "reject_reason": None,
                }
            )
            extra_suggestions.append(
                {
                    "id": f"sug-{slug}-{doc_idx:02d}-b",
                    "document_id": document_id,
                    "content_id": risky_two["content_id"],
                    "clause_id": risky_two["clause_id"],
                    "clause": risky_two["clause_type"],
                    "content": risky_two["content"],
                    "page_number": risky_two["page_number"],
                    "document": doc_type,
                    "change_type": "replace",
                    "original_text": risky_two["content"],
                    "suggested_text": suggested_text_b,
                    "author": "Aditi Krishnan",
                    "timestamp": ts(2026, month, min(day + 1, 28), 14, 20),
                    "status": suggestion_status_b,
                    "reject_reason": (
                        f"{org_name} asked the commercial team to revisit this point before legal insists on the change."
                        if suggestion_status_b == "rejected"
                        else None
                    ),
                }
            )

            extra_comments.append(
                {
                    "id": f"cmt-{slug}-{doc_idx:02d}-a",
                    "document_id": document_id,
                    "content_id": risky_one["content_id"],
                    "author": "Naveen Rao",
                    "author_id": "laccis-legal-01",
                    "text": f"This {risky_one['clause_type'].lower()} position for {org_name} needs a tighter fallback before business review.",
                    "created_at": ts(2026, month, min(day + 1, 28), 12, 5),
                }
            )
            extra_comments.append(
                {
                    "id": f"cmt-{slug}-{doc_idx:02d}-b",
                    "document_id": document_id,
                    "content_id": risky_two["content_id"],
                    "author": "Aditi Krishnan",
                    "author_id": "laccis-admin-01",
                    "text": f"Track this {risky_two['clause_type'].lower()} point for the next negotiation pass with {org_name}.",
                    "created_at": ts(2026, month, min(day + 2, 28), 10, 40),
                }
            )

            if suggestion_status_a == "accepted":
                extra_edits.append(
                    {
                        "content_id": risky_one["content_id"],
                        "original_clause": risky_one["content"],
                        "edited_clause": suggested_text_a,
                        "comment": f"Accepted legal refinement for {org_name}.",
                    }
                )

            extra_activities.append(
                {
                    "id": f"act-{slug}-doc-{doc_idx:02d}-upload",
                    "user_id": client_id,
                    "client_id": client_id,
                    "action": "Uploaded document",
                    "details": f"Document: {filename} ({doc_type})",
                    "timestamp": uploaded_at,
                }
            )
            if status == "approved":
                extra_activities.append(
                    {
                        "id": f"act-{slug}-doc-{doc_idx:02d}-approved",
                        "user_id": "laccis-legal-01",
                        "client_id": client_id,
                        "action": "Approved document",
                        "details": f"Document: {filename}",
                        "timestamp": ts(2026, month, min(day + 2, 28), 16, 0),
                    }
                )
            elif status == "rejected":
                extra_activities.append(
                    {
                        "id": f"act-{slug}-doc-{doc_idx:02d}-rejected",
                        "user_id": "laccis-legal-02",
                        "client_id": client_id,
                        "action": "Rejected document",
                        "details": f"Document: {filename}",
                        "timestamp": ts(2026, month, min(day + 2, 28), 17, 10),
                    }
                )
            if is_finalized or client_marked_final:
                extra_activities.append(
                    {
                        "id": f"act-{slug}-doc-{doc_idx:02d}-final",
                        "user_id": client_id if client_marked_final else "laccis-admin-01",
                        "client_id": client_id,
                        "action": "Finalized document",
                        "details": f"Document: {filename}",
                        "timestamp": ts(2026, month, min(day + 3, 28), 11, 10),
                    }
                )

        for shared_idx, doc_type in enumerate(EXTRA_SHARED_TYPE_SEQUENCE, start=1):
            shared_status = EXTRA_SHARED_STATUS_SEQUENCE[(client_idx + shared_idx - 2) % len(EXTRA_SHARED_STATUS_SEQUENCE)]
            month = ((client_idx + shared_idx) % 12) + 1
            day = 4 + ((client_idx * 3 + shared_idx * 2) % 22)
            shared_at = ts(2026, month, day, 15, 5)
            contract_id = f"sc-{slug}-{shared_idx:02d}"
            filename = f"{slug}-{doc_type.lower().replace(' ', '-')}-shared-{shared_idx:02d}-2026.pdf"
            accepted_at = ts(2026, month, min(day + 2, 28), 9, 15) if shared_status in {"accepted", "admin_confirmed"} else None
            is_finalized = shared_status == "admin_confirmed"

            extra_shared.append(
                SeedSharedContract(
                    id=contract_id,
                    filename=filename,
                    document_type=doc_type,
                    client_id=client_id,
                    shared_by="laccis-legal-01" if shared_idx % 2 else "laccis-admin-01",
                    shared_by_email="naveen.rao@gmail.com" if shared_idx % 2 else "aditi.krishnan@gmail.com",
                    message=f"Sharing the revised {doc_type.lower()} package for {org_name}; please review the current legal fallback language.",
                    size=0,
                    status=shared_status,
                    shared_at=shared_at,
                    file_slug=f"contracts/{filename}",
                    is_finalized=is_finalized,
                    accepted_at=accepted_at,
                )
            )

            extra_activities.append(
                {
                    "id": f"act-{slug}-shared-{shared_idx:02d}-share",
                    "user_id": "laccis-legal-01" if shared_idx % 2 else "laccis-admin-01",
                    "client_id": client_id,
                    "action": "Shared contract",
                    "details": f"{doc_type}: {filename}",
                    "timestamp": shared_at,
                }
            )
            if shared_status in {"accepted", "admin_confirmed"}:
                extra_activities.append(
                    {
                        "id": f"act-{slug}-shared-{shared_idx:02d}-accepted",
                        "user_id": client_id,
                        "client_id": client_id,
                        "action": "Accepted contract",
                        "details": f"Accepted shared contract: {filename}",
                        "timestamp": accepted_at or shared_at,
                    }
                )
            if shared_status == "admin_confirmed":
                extra_activities.append(
                    {
                        "id": f"act-{slug}-shared-{shared_idx:02d}-confirmed",
                        "user_id": "laccis-admin-01",
                        "client_id": "laccis-admin-01",
                        "action": "Confirmed deal",
                        "details": f"Deal confirmed: {filename}",
                        "timestamp": ts(2026, month, min(day + 3, 28), 11, 5),
                    }
                )
            if shared_status == "rejected":
                extra_activities.append(
                    {
                        "id": f"act-{slug}-shared-{shared_idx:02d}-rejected",
                        "user_id": "laccis-admin-01",
                        "client_id": client_id,
                        "action": "Rejected contract",
                        "details": f"Rejected shared contract: {filename}",
                        "timestamp": ts(2026, month, min(day + 2, 28), 16, 35),
                    }
                )

        extra_messages.append(
            {
                "id": f"msg-{slug}-01",
                "sender_id": "laccis-legal-01",
                "recipient_id": client_id,
                "content": f"We uploaded the latest contract package for {org_name}. The main watch items are liability, payment timing, and customer-specific fallback wording.",
                "timestamp": ts(2026, ((client_idx + 1) % 12) + 1, 8 + (client_idx % 18), 13, 15),
            }
        )
        extra_messages.append(
            {
                "id": f"msg-{slug}-02",
                "sender_id": client_id,
                "recipient_id": "laccis-legal-01",
                "content": f"Received. Our business team will review the current {org_name} mark-up and revert on any commercial escalations after the internal deal call.",
                "timestamp": ts(2026, ((client_idx + 1) % 12) + 1, 9 + (client_idx % 18), 9, 20),
            }
        )

    return {
        "users": tuple(extra_users),
        "documents": tuple(extra_documents),
        "reviews": extra_reviews,
        "shared_contracts": tuple(extra_shared),
        "suggestions": tuple(extra_suggestions),
        "comments": tuple(extra_comments),
        "messages": tuple(extra_messages),
        "activities": tuple(extra_activities),
        "edits": tuple(extra_edits),
    }


_EXTRA = _build_extra_seed()

USERS = USERS + _EXTRA["users"]
USER_MAP = {user.id: user for user in USERS}
CLIENT_DOCUMENTS = CLIENT_DOCUMENTS + _EXTRA["documents"]
DOCUMENT_REVIEWS = {**DOCUMENT_REVIEWS, **_EXTRA["reviews"]}
SHARED_CONTRACTS = SHARED_CONTRACTS + _EXTRA["shared_contracts"]
SUGGESTIONS = SUGGESTIONS + _EXTRA["suggestions"]
CLAUSE_COMMENTS = CLAUSE_COMMENTS + _EXTRA["comments"]
MESSAGES = MESSAGES + _EXTRA["messages"]
ACTIVITIES = ACTIVITIES + _EXTRA["activities"]
EDITED_CLAUSES = EDITED_CLAUSES + _EXTRA["edits"]


def all_documents() -> tuple[SeedDocument, ...]:
    return TEMPLATES + CLIENT_DOCUMENTS


def counts() -> dict[str, int]:
    clause_count = sum(len(rows) for rows in TEMPLATE_CLAUSES.values()) + sum(
        len(rows) for rows in DOCUMENT_REVIEWS.values()
    )
    return {
        "users": len(USERS),
        "documents": len(all_documents()),
        "templates": len(TEMPLATES),
        "client_documents": len(CLIENT_DOCUMENTS),
        "clauses": clause_count,
        "document_reviews": len(DOCUMENT_REVIEWS),
        "edited_clauses": len(EDITED_CLAUSES),
        "shared_contracts": len(SHARED_CONTRACTS),
        "clause_suggestions": len(SUGGESTIONS),
        "clause_comments": len(CLAUSE_COMMENTS),
        "messages": len(MESSAGES),
        "activity_log": len(ACTIVITIES),
    }


def seed_manifest() -> str:
    return json.dumps(counts(), indent=2, sort_keys=True)
