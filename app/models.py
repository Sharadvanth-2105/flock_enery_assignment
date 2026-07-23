from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, field_validator


class HierarchyNode(BaseModel):
    code: str
    name: str


class Hierarchy(BaseModel):
    zone: Optional[HierarchyNode] = None
    circle: Optional[HierarchyNode] = None
    division: Optional[HierarchyNode] = None
    subdivision: Optional[HierarchyNode] = None
    substation: Optional[HierarchyNode] = None
    feeder: Optional[HierarchyNode] = None
    dt: Optional[HierarchyNode] = None


class GeoLocation(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None


class MeterSummary(BaseModel):
    meter_id: str
    serial_no: str
    make: str
    phase_type: str
    install_status: str
    dt_code: str


class MeterDetail(BaseModel):
    meter_id: str
    serial_no: str
    make: str
    phase_type: str
    install_status: str
    install_type: Optional[str] = None
    build: Optional[str] = None
    dt_code: str
    hierarchy: Optional[Hierarchy] = None
    location: Optional[GeoLocation] = None


class EnergyReading(BaseModel):
    timestamp: str
    kwh: Optional[float] = None
    kvah: Optional[float] = None
    volt_r: Optional[float] = None

    @field_validator("kwh", "kvah", "volt_r", mode="before")
    @classmethod
    def coerce_numeric(cls, v):
        if v is None or v == "":
            return None
        try:
            return float(v)
        except (ValueError, TypeError):
            return None


class ConsumptionResponse(BaseModel):
    meter_id: str
    readings: list[EnergyReading]
    count: int


class Transformer(BaseModel):
    code: str
    name: str
    feeder_code: str
    capacity_kva: Optional[int] = None


class TransformerListResponse(BaseModel):
    data: list[Transformer]
    total: int
    page: int
    page_size: int


class MeterListResponse(BaseModel):
    data: list[MeterSummary]
    total: int
    page: int
    page_size: int
    query: Optional[str] = None


class DTNode(BaseModel):
    code: str
    name: str
    capacity_kva: Optional[int] = None
    meters: list[str] = []


class FeederNode(BaseModel):
    code: str
    name: str
    dts: list[DTNode] = []


class SubstationNode(BaseModel):
    code: str
    name: str
    feeders: list[FeederNode] = []


class SubdivisionNode(BaseModel):
    code: str
    name: str
    substations: list[SubstationNode] = []


class DivisionNode(BaseModel):
    code: str
    name: str
    subdivisions: list[SubdivisionNode] = []


class CircleNode(BaseModel):
    code: str
    name: str
    divisions: list[DivisionNode] = []


class ZoneNode(BaseModel):
    code: str
    name: str
    circles: list[CircleNode] = []


class HierarchyResponse(BaseModel):
    zones: list[ZoneNode]
    total_meters: int
    total_dts: int


class StatusBreakdown(BaseModel):
    status: str
    count: int


class PhaseBreakdown(BaseModel):
    phase_type: str
    count: int


class MakeBreakdown(BaseModel):
    make: str
    count: int


class AnalyticsSummary(BaseModel):
    total_meters: int
    total_dts: int
    total_zones: int
    by_status: list[StatusBreakdown]
    by_phase: list[PhaseBreakdown]
    by_make: list[MakeBreakdown]
