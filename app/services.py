from __future__ import annotations

import logging
import time
from collections import defaultdict
from typing import Any, Optional

from .client import UrjaPortalClient
from .config import CACHE_TTL_SECONDS
from .models import (
    AnalyticsSummary,
    CircleNode,
    DivisionNode,
    DTNode,
    EnergyReading,
    FeederNode,
    GeoLocation,
    Hierarchy,
    HierarchyNode,
    HierarchyResponse,
    MakeBreakdown,
    MeterDetail,
    MeterListResponse,
    MeterSummary,
    PhaseBreakdown,
    StatusBreakdown,
    SubdivisionNode,
    SubstationNode,
    TransformerListResponse,
    ZoneNode,
    Transformer,
)

logger = logging.getLogger(__name__)

_client: UrjaPortalClient = UrjaPortalClient()

_meter_cache: dict[str, dict[str, Any]] = {}
_meter_cache_ts: float = 0.0

_dt_cache: list[dict[str, Any]] = []
_dt_cache_ts: float = 0.0


def _cache_is_fresh(ts: float) -> bool:
    return (time.monotonic() - ts) < CACHE_TTL_SECONDS


def _sync_meters() -> None:
    global _meter_cache, _meter_cache_ts
    logger.info("Fetching meters from portal bulk export...")
    data = _client.bulk_export()
    records = data.get("data", data) if isinstance(data, dict) else data
    _meter_cache = {r["meterId"]: r for r in records}
    _meter_cache_ts = time.monotonic()
    logger.info("Cached %d meters.", len(_meter_cache))


def _ensure_meters() -> None:
    if not _cache_is_fresh(_meter_cache_ts) or not _meter_cache:
        _sync_meters()


def _sync_dts() -> None:
    global _dt_cache, _dt_cache_ts
    logger.info("Fetching DT list...")
    all_dts: list[dict] = []
    page = 1
    while True:
        resp = _client.list_transformers(page=page)
        all_dts.extend(resp.get("data", []))
        if len(all_dts) >= resp.get("total", 0):
            break
        page += 1
    _dt_cache = all_dts
    _dt_cache_ts = time.monotonic()
    logger.info("Cached %d DTs.", len(_dt_cache))


def _ensure_dts() -> None:
    if not _cache_is_fresh(_dt_cache_ts) or not _dt_cache:
        _sync_dts()


def _raw_to_summary(raw: dict) -> MeterSummary:
    return MeterSummary(
        meter_id=raw.get("meterId", ""),
        serial_no=raw.get("serialNo", ""),
        make=raw.get("make", ""),
        phase_type=raw.get("phaseType", ""),
        install_status=raw.get("installStatus", ""),
        dt_code=raw.get("dtCode", ""),
    )


def _raw_to_detail(raw: dict) -> MeterDetail:
    hier_raw = raw.get("hierarchy", {})
    geo_raw = raw.get("geo", {})

    def make_node(d: Optional[dict]) -> Optional[HierarchyNode]:
        if not d:
            return None
        return HierarchyNode(code=d.get("code", ""), name=d.get("name", ""))

    hierarchy = Hierarchy(
        zone=make_node(hier_raw.get("zone")),
        circle=make_node(hier_raw.get("circle")),
        division=make_node(hier_raw.get("division")),
        subdivision=make_node(hier_raw.get("subdivision")),
        substation=make_node(hier_raw.get("substation")),
        feeder=make_node(hier_raw.get("feeder")),
        dt=make_node(hier_raw.get("dt")),
    )

    location: Optional[GeoLocation] = None
    if geo_raw:
        try:
            location = GeoLocation(
                latitude=float(geo_raw.get("lat", 0)),
                longitude=float(geo_raw.get("lng", 0)),
            )
        except (ValueError, TypeError):
            location = None

    return MeterDetail(
        meter_id=raw.get("meterId", ""),
        serial_no=raw.get("serialNo", ""),
        make=raw.get("make", ""),
        phase_type=raw.get("phaseType", ""),
        install_status=raw.get("installStatus", ""),
        install_type=raw.get("installType"),
        build=raw.get("build"),
        dt_code=raw.get("dtCode", ""),
        hierarchy=hierarchy,
        location=location,
    )


def list_meters(
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    status: Optional[str] = None,
    phase: Optional[str] = None,
    dt_code: Optional[str] = None,
) -> MeterListResponse:
    _ensure_meters()

    records = list(_meter_cache.values())

    if q:
        q_lower = q.lower()
        records = [
            r for r in records
            if q_lower in r.get("meterId", "").lower()
            or q_lower in r.get("serialNo", "").lower()
        ]

    if status:
        records = [r for r in records if r.get("installStatus", "").lower() == status.lower()]

    if phase:
        records = [r for r in records if r.get("phaseType", "").lower() == phase.lower()]

    if dt_code:
        records = [r for r in records if r.get("dtCode", "") == dt_code]

    total = len(records)
    start = (page - 1) * page_size
    page_records = records[start : start + page_size]

    return MeterListResponse(
        data=[_raw_to_summary(r) for r in page_records],
        total=total,
        page=page,
        page_size=page_size,
        query=q or None,
    )


def get_meter(meter_id: str) -> Optional[MeterDetail]:
    _ensure_meters()
    raw = _meter_cache.get(meter_id)
    if raw is None:
        return None
    return _raw_to_detail(raw)


def get_meter_consumption(meter_id: str) -> list[EnergyReading]:
    data = _client.get_meter_energy(meter_id)
    readings_raw = data.get("data", [])
    readings = []
    for row in readings_raw:
        readings.append(
            EnergyReading(
                timestamp=row.get("timestamp", ""),
                kwh=row.get("kwh"),
                kvah=row.get("kvah"),
                volt_r=row.get("voltR"),
            )
        )
    return readings


def list_transformers(page: int = 1, page_size: int = 20) -> TransformerListResponse:
    _ensure_dts()
    total = len(_dt_cache)
    start = (page - 1) * page_size
    page_dts = _dt_cache[start : start + page_size]
    return TransformerListResponse(
        data=[
            Transformer(
                code=d.get("code", ""),
                name=d.get("name", ""),
                feeder_code=d.get("feederCode", ""),
                capacity_kva=d.get("capacityKva"),
            )
            for d in page_dts
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def get_hierarchy() -> HierarchyResponse:
    _ensure_meters()
    _ensure_dts()

    dt_meta: dict[str, dict] = {d["code"]: d for d in _dt_cache}
    zones: dict[str, ZoneNode] = {}

    def get_or_create_zone(code, name):
        if code not in zones:
            zones[code] = ZoneNode(code=code, name=name)
        return zones[code]

    def get_or_create_child(parent_list, code, name, NodeClass, **kwargs):
        for node in parent_list:
            if node.code == code:
                return node
        node = NodeClass(code=code, name=name, **kwargs)
        parent_list.append(node)
        return node

    all_dt_codes: set[str] = set()

    for raw in _meter_cache.values():
        h = raw.get("hierarchy", {})
        if not h:
            continue

        z  = h.get("zone", {})  or {}
        c  = h.get("circle", {}) or {}
        d  = h.get("division", {}) or {}
        sd = h.get("subdivision", {}) or {}
        ss = h.get("substation", {}) or {}
        f  = h.get("feeder", {}) or {}
        dt = h.get("dt", {}) or {}

        if not z.get("code") or not dt.get("code"):
            continue

        zone_node    = get_or_create_zone(z["code"], z.get("name", ""))
        circle_node  = get_or_create_child(zone_node.circles,   c["code"], c.get("name",""), CircleNode)
        div_node     = get_or_create_child(circle_node.divisions, d["code"], d.get("name",""), DivisionNode)
        subdiv_node  = get_or_create_child(div_node.subdivisions, sd["code"], sd.get("name",""), SubdivisionNode)
        ss_node      = get_or_create_child(subdiv_node.substations, ss["code"], ss.get("name",""), SubstationNode)
        feeder_node  = get_or_create_child(ss_node.feeders, f["code"], f.get("name",""), FeederNode)

        meta = dt_meta.get(dt["code"], {})
        dt_node = get_or_create_child(
            feeder_node.dts, dt["code"], dt.get("name",""), DTNode, capacity_kva=meta.get("capacityKva")
        )
        dt_node.meters.append(raw["meterId"])
        all_dt_codes.add(dt["code"])

    return HierarchyResponse(
        zones=list(zones.values()),
        total_meters=len(_meter_cache),
        total_dts=len(all_dt_codes),
    )


def get_analytics() -> AnalyticsSummary:
    _ensure_meters()
    _ensure_dts()

    records = list(_meter_cache.values())

    status_counts: dict[str, int] = defaultdict(int)
    phase_counts: dict[str, int] = defaultdict(int)
    make_counts: dict[str, int] = defaultdict(int)
    zone_codes: set[str] = set()

    for r in records:
        status_counts[r.get("installStatus", "Unknown")] += 1
        phase_counts[r.get("phaseType", "Unknown")] += 1
        make_counts[r.get("make", "Unknown")] += 1
        z = r.get("hierarchy", {}).get("zone", {})
        if z and z.get("code"):
            zone_codes.add(z["code"])

    return AnalyticsSummary(
        total_meters=len(records),
        total_dts=len(_dt_cache),
        total_zones=len(zone_codes),
        by_status=[StatusBreakdown(status=k, count=v) for k, v in sorted(status_counts.items())],
        by_phase=[PhaseBreakdown(phase_type=k, count=v) for k, v in sorted(phase_counts.items())],
        by_make=[MakeBreakdown(make=k, count=v) for k, v in sorted(make_counts.items())],
    )


def get_bulk_export() -> list[dict]:
    _ensure_meters()
    return list(_meter_cache.values())


def close_client() -> None:
    _client.close()
