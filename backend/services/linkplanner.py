import json
import logging
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv


log = logging.getLogger("cnwavehealth.linkplanner")


class LinkPlannerError(Exception):
    """LP returned a non-prediction response (missing 'link' block)."""


# Load backend/.env regardless of the process's current working directory.
# This file lives in backend/services/, so parent.parent is the backend/ folder.
_BACKEND_ENV = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_BACKEND_ENV)

LINKPLANNER_URL = os.getenv(
    "LINKPLANNER_URL",
    "https://apitest.lp.cambiumnetworks.com/cnmaestro/v1/ptp_performance",
).strip()
# .strip() defends against PowerShell/editor adding trailing \r or \n to the key.
LINKPLANNER_API_KEY = os.getenv("LINKPLANNER_API_KEY", "").strip()

log.debug("Link Planner env loaded from %s (url=%s, key_set=%s)",
          _BACKEND_ENV, LINKPLANNER_URL, bool(LINKPLANNER_API_KEY))


ANTENNAS = [
    {"product": "V3000", "variant": "high_gain", "id": "2a8d8829-e11d-417b-823f-1600833c3c5f"},
    {"product": "V3000", "variant": "mid_gain", "id": "723193c3-73f9-4a78-9b00-09a47c3b1cf5"},
    {"product": "V2000", "variant": "default", "id": "8bbd9c95-732d-49dc-9a27-c44827308f96"},
    {"product": "V5000", "variant": "default", "id": "d289296b-f730-41a4-b2c0-0410fb26d76d"},
    {"product": "V1000", "variant": "default", "id": "6b5f7168-8d8c-4862-91a7-ac86787451f8"},
]


LP_COUNTRIES = {
    "Algeria", "Angola", "Argentina", "Armenia", "Australia", "Austria", "Azerbaijan",
    "Bahrain", "Belarus", "Belgium", "Bosnia and Herzegovina", "Botswana", "Brazil",
    "Bulgaria", "Canada", "Chile", "China", "Colombia", "DR Congo", "Croatia", "Cyprus",
    "Czech Republic", "Denmark", "Ecuador", "Egypt", "Estonia", "Finland", "France",
    "Georgia", "Germany", "Ghana", "Greece", "Guam", "Hong Kong", "Hungary", "Iceland",
    "India", "Indonesia", "Ireland", "Israel", "Italy", "Japan", "Kazakhstan", "Kenya",
    "Kyrgyzstan", "Latvia", "Lesotho", "Liechtenstein", "Lithuania", "Luxembourg",
    "Macedonia", "Madagascar", "Malawi", "Malaysia", "Malta", "Mauritius", "Mexico",
    "Moldova", "Mozambique", "Myanmar", "Namibia", "Netherlands", "New Zealand",
    "Nigeria", "Norway", "Other", "Oman", "Pakistan", "Panama", "Peru", "Philippines",
    "Poland", "Portugal", "Puerto Rico", "Romania", "Russia", "Saudi Arabia", "Serbia",
    "Seychelles", "Singapore", "Slovakia", "Slovenia", "South Africa", "South Korea",
    "Spain", "Swaziland", "Sweden", "Switzerland", "Taiwan", "Tajikistan", "Tanzania",
    "Thailand", "Trinidad and Tobago", "Turkey", "Turkmenistan", "Uganda", "Ukraine",
    "United Arab Emirates", "United Kingdom", "United States", "Uzbekistan", "Venezuela",
    "Vietnam", "Zambia", "Zimbabwe",
}


def get_antenna(product: str, variant: str = "default") -> Optional[Dict[str, Any]]:
    for a in ANTENNAS:
        if a["product"].upper() == product.upper() and a["variant"] == variant:
            return a
    return None


def _product_variant(product: str) -> str:
    return "high_gain" if product.upper() == "V3000" else "default"


def _safe_float(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def build_endpoint(node: Dict[str, Any], country: str, site_altitude: float) -> Dict[str, Any]:
    coords = node["location"]["coordinates"]  # [lng, lat, ?alt]
    lng, lat = coords[0], coords[1]
    altitude = site_altitude or 0.0
    antenna_height = max(10.0, altitude)
    product = node["hardware_version"]
    antenna = get_antenna(product, variant=_product_variant(product))
    if antenna is None:
        raise ValueError(f"no antenna entry for product {product}")
    return {
        "name": node["name"],
        "latitude": lat,
        "longitude": lng,
        "maximum_height": math.ceil(max(100.0, antenna_height)),
        "end": {
            "radios": [
                {
                    "mac_address": node["mac"],
                    "equipment": {
                        "band": "60 GHz",
                        "product": product,
                        "regulation": country,
                    },
                    "antennas": [
                        {
                            "id": antenna["id"],
                            "lp_antenna_id": antenna["id"],
                            "height": antenna_height,
                        }
                    ],
                }
            ]
        },
    }


async def request_prediction(request_body: Dict[str, Any]) -> Dict[str, Any]:
    """
    POST to Link Planner. Returns parsed JSON.
    Raises httpx.HTTPStatusError on non-2xx, LinkPlannerError if response lacks 'link'.
    """
    if not LINKPLANNER_API_KEY:
        raise LinkPlannerError("LINKPLANNER_API_KEY is not set in backend/.env")
    url = f"{LINKPLANNER_URL}?secret={LINKPLANNER_API_KEY}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, json=request_body, headers={"Content-Type": "application/json"})
    resp.raise_for_status()
    data = resp.json()
    if "link" not in data:
        # LP returned a structured error (e.g. {"status": "error", ...}). Mirror reference behavior.
        log.warning("LP response missing 'link' block: %s", json.dumps(data)[:500])
        raise LinkPlannerError(f"LP response invalid: {json.dumps(data)[:200]}")
    return data


def _extract_direction_metrics(lp_response: Dict[str, Any], direction: str) -> Dict[str, Any]:
    link_data = lp_response.get("link", {})
    block = "remote" if direction == "z_to_a" else "local"
    section = lp_response.get(block, {})
    radio_info = section.get("radios", [{}])[0]
    rate_summary = link_data.get("summary", {}).get(block, {})
    mcs_detail = link_data.get("details", {}).get(block, {})

    rssi_raw = rate_summary.get("operational_receive_power", "") or ""
    m = re.search(r"-?\d+", str(rssi_raw))
    predicted_rssi = int(m.group()) if m else None

    predicted_eirp = _safe_float(radio_info.get("power", {}).get("operational_eirp"))

    predicted_fade_margin: Optional[float] = None
    for mcs_key, mcs_data in mcs_detail.items():
        mcs_id = re.search(r"MCS(\d+)", mcs_key)
        if mcs_id and int(mcs_id.group(1)) == 2:
            predicted_fade_margin = _safe_float(mcs_data.get("Fade Margin (dB)"))
            break

    return {
        "predicted_rssi": predicted_rssi,
        "predicted_eirp": predicted_eirp,
        "predicted_fade_margin": predicted_fade_margin,
    }


def parse_prediction_per_node(
    lp_response: Dict[str, Any], a_node_name: str, z_node_name: str
) -> Dict[str, Dict[str, Any]]:
    """
    Returns { node_name: { predicted_rssi, predicted_eirp, predicted_fade_margin } }
    for both endpoints of the link. The 'local' block in the LP response corresponds
    to the A node; 'remote' to the Z node.
    """
    return {
        a_node_name: _extract_direction_metrics(lp_response, direction="a_to_z"),
        z_node_name: _extract_direction_metrics(lp_response, direction="z_to_a"),
    }


def extract_link_distance_m(lp_response: Dict[str, Any]) -> Optional[float]:
    """Pull link.columns.range_m from the LP response (distance in meters)."""
    columns = (lp_response.get("link") or {}).get("columns") or {}
    raw = columns.get("range_m")
    try:
        return float(raw) if raw is not None else None
    except (TypeError, ValueError):
        return None


def resolve_country(controller_country: Optional[str]) -> str:
    if controller_country and controller_country in LP_COUNTRIES:
        return controller_country
    return "FCC"
