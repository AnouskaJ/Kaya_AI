from relaygate.domain.models import InterfaceKind, Obligation

MV_SWITCHGEAR_V1: tuple[Obligation, ...] = (
    Obligation(
        key="delivery_custody",
        interface_kind=InterfaceKind.LOGISTICS,
        title="Delivery and custody",
        required_outcome="A party accepts delivery, custody, and storage conditions.",
        criticality="high",
        keywords=["delivery", "custody", "storage", "damage", "accept"],
    ),
    Obligation(
        key="rigging_placement",
        interface_kind=InterfaceKind.PHYSICAL,
        title="Rigging and placement",
        required_outcome="A party owns lifting, rigging, and placement of the lineup.",
        criticality="high",
        keywords=["rigging", "lifting", "placement", "crane", "unload"],
    ),
    Obligation(
        key="foundation_anchorage",
        interface_kind=InterfaceKind.PHYSICAL,
        title="Foundation, anchorage, and clearances",
        required_outcome="A party owns the pad, anchorage, and required working clearances.",
        criticality="high",
        keywords=["foundation", "pad", "anchorage", "clearance", "base"],
    ),
    Obligation(
        key="electrical_terminations",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Electrical terminations",
        required_outcome="A party owns incoming and outgoing conductors and terminations.",
        criticality="high",
        keywords=["termination", "feeder", "cable", "busway", "lug"],
    ),
    Obligation(
        key="grounding",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Grounding",
        required_outcome="A party owns grounding and grounding verification.",
        criticality="high",
        keywords=["ground", "earthing", "bonding"],
    ),
    Obligation(
        key="controls_point_mapping",
        interface_kind=InterfaceKind.CONTROLS,
        title="Controls point mapping",
        required_outcome="A party owns BMS/DCIM point mapping and functional verification.",
        criticality="high",
        keywords=["bms", "dcim", "point mapping", "gateway", "alarm", "modbus"],
    ),
    Obligation(
        key="controls_programming",
        interface_kind=InterfaceKind.CONTROLS,
        title="Controls programming and alarm verification",
        required_outcome="A party owns controls programming and alarm verification.",
        criticality="high",
        keywords=["programming", "alarm verification", "sequence", "controls"],
    ),
    Obligation(
        key="fat_acceptance",
        interface_kind=InterfaceKind.COMMISSIONING,
        title="Factory acceptance",
        required_outcome="A party owns FAT witnessing, acceptance, and closure of exceptions.",
        criticality="high",
        keywords=["fat", "factory acceptance", "witness", "exception"],
    ),
    Obligation(
        key="commissioning_support",
        interface_kind=InterfaceKind.COMMISSIONING,
        title="Commissioning support",
        required_outcome="A party owns OEM support during startup and integrated testing.",
        criticality="medium",
        keywords=["commissioning", "startup", "integrated testing", "ist"],
    ),
    Obligation(
        key="turnover_warranty",
        interface_kind=InterfaceKind.COMMERCIAL,
        title="Turnover, training, and warranty",
        required_outcome="A party owns manuals, training, warranty terms, and handover evidence.",
        criticality="medium",
        keywords=["manual", "training", "warranty", "handover", "o&m"],
    ),
)


def template_for(equipment_type: str) -> tuple[Obligation, ...]:
    if equipment_type != "mv_switchgear":
        raise ValueError(
            f"No interface template exists for {equipment_type!r}. "
            "v0.1 supports mv_switchgear only."
        )
    return MV_SWITCHGEAR_V1
