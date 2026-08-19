# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Typed inputs/outputs of the estimation engine.

Everything here is plain Python — no ORM. The ORM layer builds these from
records and persists the results; the engine itself stays deterministic and
side-effect free so it can be golden-tested and later calibrated against
client historical quotes.
"""
from dataclasses import dataclass, field


class EstimationError(Exception):
    """Raised when a specification cannot be estimated at all."""


class RouteNotFeasible(Exception):
    """Raised internally when one candidate route cannot run the job."""


@dataclass(frozen=True)
class MaterialInput:
    product_id: int
    name: str
    sheet_width_mm: float
    sheet_height_mm: float
    unit_cost: float
    cost_source: str  # e.g. 'estimating_rate', 'standard_cost', 'supplier_rate'


@dataclass(frozen=True)
class ResourceInput:
    id: int
    name: str
    process_code: str
    process_name: str
    process_category: str      # prepress / printing / finishing / packing
    quantity_basis: str        # press_sheet / finished_unit / impression / plate / fixed
    resource_type: str         # workcenter / vendor
    setup_time_min: float = 0.0
    setup_cost: float = 0.0
    run_rate_basis: str = 'per_unit'
    run_rate_value: float = 0.0
    run_speed_per_hour: float = 0.0
    min_charge: float = 0.0
    min_sheet_width_mm: float = 0.0
    min_sheet_height_mm: float = 0.0
    max_sheet_width_mm: float = 0.0
    max_sheet_height_mm: float = 0.0
    max_colours: int = 0
    requires_plates: bool = False
    waste_setup_sheets: float = 0.0
    waste_run_pct: float = 0.0
    is_perfecting: bool = False
    workcenter_id: int = 0
    vendor_id: int = 0
    service_product_id: int = 0

    def sheet_fits(self, width_mm, height_mm):
        if self.min_sheet_width_mm and width_mm < self.min_sheet_width_mm:
            return False
        if self.min_sheet_height_mm and height_mm < self.min_sheet_height_mm:
            return False
        if self.max_sheet_width_mm and width_mm > self.max_sheet_width_mm:
            return False
        if self.max_sheet_height_mm and height_mm > self.max_sheet_height_mm:
            return False
        return True


@dataclass(frozen=True)
class ComponentInput:
    role: str                  # body / cover / insert
    material: MaterialInput
    colours_front: int
    colours_back: int


@dataclass(frozen=True)
class FinishingInput:
    process_code: str
    apply_to: str = 'all'      # all / cover_only / body_only


@dataclass(frozen=True)
class SpecInput:
    finished_width_mm: float
    finished_height_mm: float
    bleed_mm: float
    pages: int                 # 0 for flat products
    has_pages: bool
    open_width_mm: float = 0.0
    open_height_mm: float = 0.0
    components: tuple = ()
    finishing: tuple = ()      # ordered FinishingInput
    quantities: tuple = ()


@dataclass(frozen=True)
class EngineConfig:
    margin_pct: float = 30.0
    overhead_pct: float = 8.0
    gripper_mm: float = 12.0


@dataclass
class CostLine:
    section: str               # material/prepress/printing/finishing/outsource/packing/overhead
    description: str
    quantity: float
    uom_label: str
    rate: float
    rate_source: str
    amount: float
    process_code: str = ''
    resource_id: int = 0
    product_id: int = 0
    duration_min: float = 0.0  # expected work-center time (0 for vendors/materials)
    workcenter_id: int = 0


@dataclass
class OptionResult:
    quantity: float
    route_name: str
    printing_resource_id: int
    lines: list = field(default_factory=list)
    planned_cost: float = 0.0
    unit_cost: float = 0.0
    price_unit: float = 0.0
    price_total: float = 0.0
    margin_pct: float = 0.0
    trace: dict = field(default_factory=dict)
