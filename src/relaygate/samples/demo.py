from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from relaygate.domain.models import DocumentKind
from relaygate.infrastructure.workspace import ProjectWorkspace, WorkspaceError

DocumentFixture = tuple[str, DocumentKind, str]


@dataclass(frozen=True)
class DemoScenario:
    name: str
    project_name: str
    package_name: str
    package_ref: str
    documents: tuple[DocumentFixture, ...]
    requires_local_llm: bool = False


TAGGED_DEMO_DOCUMENTS: tuple[DocumentFixture, ...] = (
    (
        "01_switchgear_specification.txt",
        DocumentKind.SPECIFICATION,
        """Project Atlas — MV Switchgear technical requirements

REQ: delivery_custody - The package requires documented delivery acceptance, custody transfer, and dry storage.
REQ: rigging_placement - The package requires an approved rigging and placement plan before unloading.
REQ: foundation_anchorage - The package requires a completed equipment pad, anchorage, and working clearances.
REQ: electrical_terminations - The package requires incoming and outgoing feeder and busway terminations.
REQ: grounding - The package requires grounding and bonding verification before energization.
REQ: controls_point_mapping - The package requires BMS/DCIM point mapping, gateway integration, and functional verification.
REQ: controls_programming - The package requires controls programming and alarm verification under normal and failure modes.
REQ: fat_acceptance - The package requires a witnessed FAT with written disposition of exceptions.
REQ: commissioning_support - The package requires OEM support for startup and integrated systems testing.
REQ: turnover_warranty - The package requires O&M manuals, training, warranty terms, and handover evidence.
""",
    ),
    (
        "02_owner_purchase_order.txt",
        DocumentKind.PURCHASE_ORDER,
        """Purchase Order PO-ATLAS-014
Package: MV-SWGR-A

OWNER: delivery_custody=OEM vendor accepts custody until signed delivery acceptance.
OWNER: fat_acceptance=OEM vendor provides factory test support and closes manufacturing exceptions.
OWNER: commissioning_support=OEM vendor provides remote and on-site startup support as scheduled.
OWNER: turnover_warranty=OEM vendor supplies O&M manuals, training, warranty, and turnover documents.

The PO covers factory-built switchgear. Site installation and downstream controls work are governed by contractor scopes.
""",
    ),
    (
        "03_gc_electrical_scope.txt",
        DocumentKind.CONTRACTOR_SCOPE,
        """Electrical Contractor Scope — Project Atlas

OWNER: rigging_placement=Electrical contractor owns unloading coordination, rigging, and final placement.
OWNER: foundation_anchorage=General contractor owns pad readiness and anchors; electrical contractor verifies fit before placement.
OWNER: electrical_terminations=Electrical contractor owns incoming feeder, outgoing busway, and field terminations.
OWNER: grounding=Electrical contractor owns grounding, bonding, and continuity verification.
OWNER: controls_programming=Controls contractor owns controls programming and alarm verification for assigned equipment.

EXCLUDE: controls_point_mapping - Electrical contractor excludes BMS/DCIM gateway selection and owner-furnished switchgear point mapping.
""",
    ),
    (
        "04_controls_scope.txt",
        DocumentKind.CONTROLS_SCOPE,
        """Controls Contractor Scope — Project Atlas

OWNER: controls_programming=Controls contractor programs assigned points after an approved point map is issued.
EXCLUDE: controls_point_mapping - Owner-furnished switchgear gateway procurement and point-map authorship are excluded from this scope.
""",
    ),
    (
        "05_vendor_submittal.txt",
        DocumentKind.VENDOR_SUBMITTAL,
        """OEM technical submittal — MV-SWGR-A

The lineup includes a Modbus gateway option. Final BMS/DCIM point mapping must be issued by the project team before programming.
The lineup is supplied with lifting provisions and shipping braces.
""",
    ),
    (
        "06_fat_plan.txt",
        DocumentKind.FAT_PLAN,
        """Factory Acceptance Test Plan — MV-SWGR-A

VERIFY: delivery_custody - Delivery condition and storage requirements are documented for handoff.
VERIFY: rigging_placement - OEM lifting-point information is issued for the placement plan.
VERIFY: foundation_anchorage - Approved dimensions and anchor requirements are verified against shop drawings.
VERIFY: electrical_terminations - Terminal and lug schedules are verified against approved drawings.
VERIFY: grounding - Grounding provisions are inspected and continuity requirements are listed for site verification.
VERIFY: controls_programming - Controls programming and alarm verification are included in the functional test plan.
VERIFY: fat_acceptance - FAT witness records and exception disposition are retained.
VERIFY: commissioning_support - OEM startup and integrated-testing support is listed in the commissioning matrix.
VERIFY: turnover_warranty - Turnover documents, training, and warranty records are listed in the closeout register.

The FAT plan does not include BMS/DCIM point-map authorship or gateway functional verification.
""",
    ),
    (
        "07_schedule.txt",
        DocumentKind.SCHEDULE,
        """Project Atlas milestone extract

MV-SWGR-A factory release: 2027-02-10
MV-SWGR-A FAT: 2027-03-01
MV-SWGR-A delivery: 2027-04-05
MV-SWGR-A startup: 2027-05-12
""",
    ),
)


NATURAL_LANGUAGE_DOCUMENTS: tuple[DocumentFixture, ...] = (
    (
        "01_switchgear_specification.txt",
        DocumentKind.SPECIFICATION,
        """Project Helios - MV Switchgear Requirements

The MV switchgear manufacturer shall protect the lineup through delivery, documented custody transfer, and dry storage until the receiving party signs the delivery record.
The installation team shall have an approved rigging and lifting plan before switchgear placement.
The equipment foundation pad, anchorage, and working clearances shall be complete before the lineup is set.
Incoming feeder and outgoing busway terminations shall be installed and verified before energization.
The lineup shall have grounding and bonding continuity verified before energization.
BMS/DCIM point mapping, gateway integration, and functional verification are required for the switchgear package.
Controls programming and alarm verification shall cover normal and failure modes.
A witnessed factory acceptance test shall record and close all exceptions.
OEM commissioning support shall be available for startup and integrated systems testing.
O&M manuals, training, warranty terms, and handover records shall be provided before turnover.
""",
    ),
    (
        "02_owner_purchase_order.txt",
        DocumentKind.PURCHASE_ORDER,
        """Purchase Order PO-HELIOS-031
Package: MV-SWGR-H

The OEM vendor shall maintain switchgear custody until signed delivery acceptance and shall provide storage requirements.
The OEM vendor shall conduct the factory acceptance test, close manufacturing exceptions, and retain the witness record.
The OEM vendor shall provide on-site startup and integrated testing support when the commissioning schedule calls for it.
The OEM vendor shall furnish O&M manuals, operator training, warranty documentation, and final turnover records.
Site installation, feeder terminations, and controls work are performed under separate contractor scopes.
""",
    ),
    (
        "03_gc_electrical_scope.txt",
        DocumentKind.CONTRACTOR_SCOPE,
        """Electrical Contractor Scope - Project Helios

The electrical contractor shall coordinate unloading, rigging, lifting, and final placement of the MV switchgear lineup.
The general contractor shall complete the equipment foundation pad and anchorage; the electrical contractor shall verify fit and working clearance before placement.
The electrical contractor shall install and test incoming feeder, outgoing busway, and field terminations.
The electrical contractor shall install grounding and bonding and shall perform continuity verification.
The controls subcontractor shall program assigned controls sequences and perform alarm verification after an approved point map is issued.
The electrical contractor scope excludes BMS/DCIM gateway selection and owner-furnished switchgear point-map authorship.
""",
    ),
    (
        "04_controls_scope.txt",
        DocumentKind.CONTROLS_SCOPE,
        """Controls Subcontractor Scope - Project Helios

The controls subcontractor shall configure assigned BMS points and perform alarm testing only after an approved switchgear point map is issued.
Owner-furnished switchgear gateway procurement and BMS/DCIM point-map authorship are excluded from this controls scope.
""",
    ),
    (
        "05_vendor_submittal.txt",
        DocumentKind.VENDOR_SUBMITTAL,
        """OEM Technical Submittal - MV-SWGR-H

The lineup includes lifting provisions, shipping braces, grounding points, feeder lugs, and an optional Modbus gateway.
An approved BMS/DCIM point map is required before controls programming can begin.
The OEM will provide lifting-point information and terminal schedules for field verification.
""",
    ),
    (
        "06_fat_and_commissioning_plan.txt",
        DocumentKind.FAT_PLAN,
        """Factory Acceptance and Commissioning Plan - MV-SWGR-H

Delivery condition and dry-storage requirements shall be verified at custody handoff.
Lifting-point information shall be verified against the rigging and placement plan.
Foundation dimensions, anchorage, and required clearances shall be inspected against approved shop drawings.
Feeder, busway, terminal, and lug schedules shall be verified against the approved drawings.
Grounding and bonding continuity shall be inspected before energization.
Controls programming and alarm verification shall be demonstrated during functional testing.
The factory acceptance witness record and exception disposition shall be retained.
OEM startup and integrated-testing support shall be verified in the commissioning matrix.
Turnover manuals, training, and warranty records shall be verified in the closeout register.
The plan does not include BMS/DCIM point-map authorship or gateway functional verification.
""",
    ),
    (
        "07_schedule.txt",
        DocumentKind.SCHEDULE,
        """Project Helios Milestone Extract

MV-SWGR-H factory release: 2027-02-10
MV-SWGR-H FAT: 2027-03-01
MV-SWGR-H delivery: 2027-04-05
MV-SWGR-H startup: 2027-05-12
""",
    ),
)


SCENARIOS: dict[str, DemoScenario] = {
    "tagged": DemoScenario(
        name="tagged",
        project_name="Project Atlas - RelayGate Deterministic Demonstration",
        package_name="MV Switchgear A",
        package_ref="MV-SWGR-A",
        documents=TAGGED_DEMO_DOCUMENTS,
    ),
    "natural": DemoScenario(
        name="natural",
        project_name="Project Helios - RelayGate Local LLM Demonstration",
        package_name="MV Switchgear H",
        package_ref="MV-SWGR-H",
        documents=NATURAL_LANGUAGE_DOCUMENTS,
        requires_local_llm=True,
    ),
}


def create_demo(root: Path, scenario_name: str = "tagged") -> ProjectWorkspace:
    scenario = SCENARIOS.get(scenario_name)
    if scenario is None:
        supported = ", ".join(sorted(SCENARIOS))
        raise WorkspaceError(
            f"Unknown demo scenario {scenario_name!r}. Choose one of: {supported}."
        )
    workspace = ProjectWorkspace(root)
    workspace.initialize(scenario.project_name)
    workspace.add_package(
        name=scenario.package_name,
        equipment_type="mv_switchgear",
        external_ref=scenario.package_ref,
    )
    for filename, kind, content in scenario.documents:
        workspace.add_text_document(filename, content.strip() + "\n", kind)
    return workspace
