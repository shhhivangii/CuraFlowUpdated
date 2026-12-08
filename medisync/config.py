"""Central configuration, domain thresholds, CuraFlow palette, and facility network metadata."""

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class FacilityMeta:
    """Metadata for a healthcare facility in the supply network."""

    name: str
    facility_type: str
    latitude: float
    longitude: float
    cold_chain_capable: bool
    service_population: int


# Threshold constants (single source of truth across forecasting, expiry, and UI)
HIGH_RISK_DAYS: float = 7.0
MEDIUM_RISK_DAYS: float = 14.0
EXPIRY_CRITICAL_DAYS: int = 14
EXPIRY_WARNING_DAYS: int = 30
EXPIRY_WATCH_DAYS: int = 60
MIN_USABLE_SHELF_LIFE_DAYS: int = 7
HISTORY_DAYS: int = 90
DEFAULT_COVERAGE_DAYS: int = 30
MAX_UPLOAD_SIZE_BYTES: int = 2 * 1024 * 1024  # 2 MB cap for CSV uploads

# CuraFlow enterprise navy-blue palette (zero purple/violet accents)
PALETTE: Dict[str, str] = {
    "deep_navy": "#101E35",
    "dark_blue": "#19365B",
    "steel_blue": "#315C85",
    "pale_blue": "#DCE8F5",
    "bg": "#F5F7FA",
    "card": "#FFFFFF",
    "text": "#202B3C",
    "muted": "#5F6B7A",
    "critical": "#C94B50",
    "warning": "#D97706",
    "healthy": "#39866B",
    "border": "#E2E8F0",
}

FACILITIES: Dict[str, FacilityMeta] = {
    "City General Hospital": FacilityMeta(
        name="City General Hospital",
        facility_type="Tertiary Hub",
        latitude=28.6139,
        longitude=77.2090,
        cold_chain_capable=True,
        service_population=180_000,
    ),
    "Northside Medical Centre": FacilityMeta(
        name="Northside Medical Centre",
        facility_type="District Hospital",
        latitude=28.7041,
        longitude=77.1025,
        cold_chain_capable=True,
        service_population=95_000,
    ),
    "Riverside Clinic": FacilityMeta(
        name="Riverside Clinic",
        facility_type="Primary Health Centre",
        latitude=28.5355,
        longitude=77.3910,
        cold_chain_capable=False,
        service_population=42_000,
    ),
    "Eastvalley PHC": FacilityMeta(
        name="Eastvalley PHC",
        facility_type="Rural Clinic",
        latitude=28.6692,
        longitude=77.4538,
        cold_chain_capable=True,
        service_population=36_000,
    ),
    "Hilltop Community Pharmacy": FacilityMeta(
        name="Hilltop Community Pharmacy",
        facility_type="Last-Mile Dispensary",
        latitude=28.4595,
        longitude=77.0266,
        cold_chain_capable=False,
        service_population=28_000,
    ),
}

# Average road speed (km/h) and base dispatch overhead (hours) for transit estimates
AVG_TRANSPORT_SPEED_KMH: float = 32.0
DISPATCH_HANDLING_HOURS: float = 2.0
COST_PER_KM_INR: float = 18.0
BASE_TRANSFER_FEE_INR: float = 250.0

# Medicine catalog: (name, category, base_total_stock, min_stock, lead_time_days, unit_cost_inr, cold_chain)
MEDICINE_CATALOG: Tuple[Tuple[str, str, int, int, int, int, bool], ...] = (
    ("Paracetamol 500 mg", "Analgesic", 520, 45, 10, 6, False),
    ("Amoxicillin 250 mg", "Antibiotic", 240, 35, 12, 24, False),
    ("ORS Sachets", "Rehydration", 640, 60, 7, 12, False),
    ("Cetirizine 10 mg", "Antihistamine", 190, 25, 9, 8, False),
    ("Metformin 500 mg", "Antidiabetic", 160, 30, 14, 15, False),
    ("Azithromycin 500 mg", "Antibiotic", 115, 28, 15, 42, False),
    ("Salbutamol Inhaler", "Respiratory", 125, 22, 11, 145, False),
    ("Omeprazole 20 mg", "Gastrointestinal", 260, 40, 10, 18, False),
    ("Insulin Glargine", "Antidiabetic", 96, 20, 8, 320, True),
    ("Ibuprofen 400 mg", "Analgesic", 210, 30, 12, 10, False),
    ("Oxytocin Injection", "Maternal Care", 88, 18, 9, 85, True),
    ("Cefixime 200 mg", "Antibiotic", 95, 24, 14, 54, False),
)
