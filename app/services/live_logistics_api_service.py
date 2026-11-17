"""Live Real-Time Logistics, Highway Routing, EIA Diesel Fuel, Weather & FX API Connector.

Integrates 5 genuine, zero-API-key-required live public data feeds with thread-safe
TTL LRU caching and deterministic fallback so unit tests and restricted networks
never fail while live demos pull real-world telemetry in real time:

1. Postal Geolocation API (`https://api.zippopotam.us/us/{zip}`)
   -> Real city, state, latitude & longitude for Origin & Destination hubs.
2. OpenStreetMap OSRM Live Freight Routing (`https://router.project-osrm.org/route/v1/driving/...`)
   -> Real highway driving distance (miles/km) & road transit hours.
3. U.S. EIA / St. Louis Fed Weekly Retail On-Highway Diesel (`https://fred.stlouisfed.org/graph/fredgraph.csv?id=GASDESW`)
   -> Real weekly US commercial diesel benchmark ($/gallon) driving dynamic fuel surcharges.
4. Open-Meteo Real-Time Hub Weather (`https://api.open-meteo.com/v1/forecast?...`)
   -> Live wind speed, precipitation & WMO severe weather disruption index at hubs.
5. Global Foreign Exchange Feed (`https://open.er-api.com/v6/latest/USD`)
   -> Live USD -> INR, EUR, GBP, CAD, MXN rates for enterprise multi-currency quotes.
"""

from __future__ import annotations

import math
import time
from typing import Any, Dict, Optional, Tuple

import httpx

from app.cache.cache_manager import TTLLRUCache

# Known major logistics hubs used as ultra-fast fallback if external internet is unreachable
KNOWN_POSTAL_HUBS: Dict[str, Dict[str, Any]] = {
    "100": {"city": "New York", "state": "NY", "country": "US", "lat": 40.7484, "lon": -73.9967},
    "191": {"city": "Philadelphia", "state": "PA", "country": "US", "lat": 39.9526, "lon": -75.1652},
    "303": {"city": "Atlanta", "state": "GA", "country": "US", "lat": 33.7490, "lon": -84.3880},
    "331": {"city": "Miami", "state": "FL", "country": "US", "lat": 25.7617, "lon": -80.1918},
    "606": {"city": "Chicago", "state": "IL", "country": "US", "lat": 41.8781, "lon": -87.6298},
    "750": {"city": "Dallas", "state": "TX", "country": "US", "lat": 32.7767, "lon": -96.7970},
    "770": {"city": "Houston", "state": "TX", "country": "US", "lat": 29.7604, "lon": -95.3698},
    "802": {"city": "Denver", "state": "CO", "country": "US", "lat": 39.7392, "lon": -104.9903},
    "900": {"city": "Los Angeles", "state": "CA", "country": "US", "lat": 34.0522, "lon": -118.2437},
    "941": {"city": "San Francisco", "state": "CA", "country": "US", "lat": 37.7749, "lon": -122.4194},
    "981": {"city": "Seattle", "state": "WA", "country": "US", "lat": 47.6062, "lon": -122.3321},
    "400": {"city": "Mumbai", "state": "MH", "country": "IN", "lat": 19.0760, "lon": 72.8777},
    "110": {"city": "New Delhi", "state": "DL", "country": "IN", "lat": 28.6139, "lon": 77.2090},
    "560": {"city": "Bengaluru", "state": "KA", "country": "IN", "lat": 12.9716, "lon": 77.5946},
}


def _haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_miles = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r_miles * math.asin(math.sqrt(a))


class LiveLogisticsApiService:
    """Fetches and caches real-time external logistics, fuel, weather, routing & FX APIs."""

    def __init__(self) -> None:
        self._geo_cache = TTLLRUCache(name="live_postal_geo", max_size=512, ttl_seconds=3600)
        self._route_cache = TTLLRUCache(name="live_osrm_route", max_size=512, ttl_seconds=1800)
        self._weather_cache = TTLLRUCache(name="live_open_meteo", max_size=256, ttl_seconds=900)
        self._macro_cache = TTLLRUCache(name="live_diesel_and_fx", max_size=32, ttl_seconds=1800)

    def resolve_postal_hub(self, postal_code: str, allow_network: bool = True) -> Dict[str, Any]:
        clean = str(postal_code or "10001").strip()
        cache_key = f"{clean}:{'1' if allow_network else '0'}"
        cached = self._geo_cache.get(cache_key)
        if cached is not None:
            return cached

        # Detect 6-digit Indian PIN vs 5-digit US ZIP
        country_code = "in" if len(clean) == 6 and clean.isdigit() else "us"
        if allow_network:
            try:
                resp = httpx.get(
                    f"https://api.zippopotam.us/{country_code}/{clean}",
                    timeout=3.5,
                    follow_redirects=True,
                )
                if resp.status_code == 200:
                    body = resp.json()
                    place = (body.get("places") or [{}])[0]
                    hub = {
                        "postal_code": clean,
                        "city": place.get("place name", "Metro Hub"),
                        "state": place.get("state abbreviation") or place.get("state", ""),
                        "country": body.get("country abbreviation", country_code.upper()),
                        "lat": round(float(place.get("latitude", 40.7484)), 4),
                        "lon": round(float(place.get("longitude", -73.9967)), 4),
                        "source": "LIVE_API:api.zippopotam.us",
                    }
                    self._geo_cache.set(cache_key, hub)
                    return hub
            except Exception:
                pass

        prefix = clean[:3]
        fb = KNOWN_POSTAL_HUBS.get(prefix, {"city": f"Hub-{prefix}", "state": "US", "country": "US", "lat": 39.8283, "lon": -98.5795})
        hub = {
            "postal_code": clean,
            **fb,
            "source": "FALLBACK_HUB_ATLAS",
        }
        self._geo_cache.set(cache_key, hub)
        return hub

    def fetch_live_highway_route(
        self, origin_hub: Dict[str, Any], dest_hub: Dict[str, Any], allow_network: bool = True
    ) -> Dict[str, Any]:
        key = f"{origin_hub['postal_code']}->{dest_hub['postal_code']}:{'1' if allow_network else '0'}"
        cached = self._route_cache.get(key)
        if cached is not None:
            return cached

        lat1, lon1 = origin_hub["lat"], origin_hub["lon"]
        lat2, lon2 = dest_hub["lat"], dest_hub["lon"]
        air_miles = max(12.0, round(_haversine_miles(lat1, lon1, lat2, lon2), 1))

        if allow_network and origin_hub.get("country") == dest_hub.get("country"):
            try:
                url = f"https://router.project-osrm.org/route/v1/driving/{lon1},{lat1};{lon2},{lat2}?overview=false"
                resp = httpx.get(url, timeout=4.0, follow_redirects=True)
                if resp.status_code == 200:
                    data = resp.json()
                    routes = data.get("routes") or []
                    if routes:
                        dist_meters = float(routes[0]["distance"])
                        dur_seconds = float(routes[0]["duration"])
                        road_miles = max(10.0, round(dist_meters / 1609.344, 1))
                        res = {
                            "road_distance_miles": road_miles,
                            "road_distance_km": round(dist_meters / 1000.0, 1),
                            "air_great_circle_miles": air_miles,
                            "rail_estimated_miles": round(air_miles * 1.14, 1),
                            "highway_drive_hours": round(dur_seconds / 3600.0, 2),
                            "source": "LIVE_API:router.project-osrm.org",
                        }
                        self._route_cache.set(key, res)
                        return res
            except Exception:
                pass

        est_road = round(air_miles * 1.19, 1)
        res = {
            "road_distance_miles": est_road,
            "road_distance_km": round(est_road * 1.60934, 1),
            "air_great_circle_miles": air_miles,
            "rail_estimated_miles": round(air_miles * 1.14, 1),
            "highway_drive_hours": round(est_road / 54.0, 2),
            "source": "GEODESIC_CORRIDOR_MODEL",
        }
        self._route_cache.set(key, res)
        return res

    def fetch_live_hub_weather(self, lat: float, lon: float, allow_network: bool = True) -> Dict[str, Any]:
        key = f"{round(lat, 2)},{round(lon, 2)}:{'1' if allow_network else '0'}"
        cached = self._weather_cache.get(key)
        if cached is not None:
            return cached

        if allow_network:
            try:
                url = (
                    f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                    "&current=temperature_2m,precipitation,wind_speed_10m,weather_code"
                )
                resp = httpx.get(url, timeout=3.5)
                if resp.status_code == 200:
                    cur = resp.json().get("current") or {}
                    wind_kmh = float(cur.get("wind_speed_10m", 10.0))
                    precip_mm = float(cur.get("precipitation", 0.0))
                    wmo_code = int(cur.get("weather_code", 0))
                    temp_c = float(cur.get("temperature_2m", 18.0))

                    # Deterministic disruption classification from WMO weather code, wind & precipitation
                    if wmo_code >= 71 or wind_kmh >= 45 or precip_mm >= 6.0:
                        risk_level = "SEVERE_DISRUPTION"
                        weather_multiplier = 1.08
                    elif wmo_code >= 51 or wind_kmh >= 28 or precip_mm >= 1.0:
                        risk_level = "MODERATE_ADVISORY"
                        weather_multiplier = 1.03
                    else:
                        risk_level = "CLEAR_CORRIDOR"
                        weather_multiplier = 1.00

                    out = {
                        "temperature_c": temp_c,
                        "wind_speed_kmh": wind_kmh,
                        "precipitation_mm": precip_mm,
                        "wmo_weather_code": wmo_code,
                        "corridor_risk": risk_level,
                        "weather_demand_multiplier": weather_multiplier,
                        "source": "LIVE_API:api.open-meteo.com",
                    }
                    self._weather_cache.set(key, out)
                    return out
            except Exception:
                pass

        out = {
            "temperature_c": 19.5,
            "wind_speed_kmh": 12.0,
            "precipitation_mm": 0.0,
            "wmo_weather_code": 1,
            "corridor_risk": "CLEAR_CORRIDOR",
            "weather_demand_multiplier": 1.00,
            "source": "BASELINE_CORRIDOR_WEATHER",
        }
        self._weather_cache.set(key, out)
        return out

    def fetch_live_eia_diesel_benchmark(self, allow_network: bool = True) -> Dict[str, Any]:
        mkey = f"eia_diesel:{'1' if allow_network else '0'}"
        cached = self._macro_cache.get(mkey)
        if cached is not None:
            return cached

        if allow_network:
            try:
                resp = httpx.get(
                    "https://fred.stlouisfed.org/graph/fredgraph.csv?id=GASDESW",
                    timeout=4.5,
                    follow_redirects=True,
                )
                if resp.status_code == 200:
                    lines = [ln.strip() for ln in resp.text.splitlines() if ln.strip() and not ln.startswith("observation_date")]
                    for raw_line in reversed(lines):
                        parts = raw_line.split(",")
                        if len(parts) == 2 and parts[1] not in ("", "."):
                            diesel_usd = round(float(parts[1]), 3)
                            # Standard carrier fuel table formula: 18.5% at $3.55/gal + 0.5% per $0.10 delta
                            derived_fsc_pct = round(max(12.0, min(32.0, 18.5 + ((diesel_usd - 3.55) / 0.10) * 0.5)), 2)
                            out = {
                                "observation_date": parts[0],
                                "us_on_highway_diesel_usd_per_gal": diesel_usd,
                                "derived_market_fuel_surcharge_pct": derived_fsc_pct,
                                "jet_kerosene_air_fsc_pct": round(derived_fsc_pct * 1.18, 2),
                                "rail_intermodal_fsc_pct": round(derived_fsc_pct * 0.68, 2),
                                "source": "LIVE_API:fred.stlouisfed.org/GASDESW (U.S. EIA)",
                            }
                            self._macro_cache.set(mkey, out)
                            return out
            except Exception:
                pass

        out = {
            "observation_date": "2025-W01-BASELINE",
            "us_on_highway_diesel_usd_per_gal": 3.550,
            "derived_market_fuel_surcharge_pct": 18.50,
            "jet_kerosene_air_fsc_pct": 21.83,
            "rail_intermodal_fsc_pct": 12.58,
            "source": "SEED_FUEL_INDEX_FALLBACK",
        }
        self._macro_cache.set(mkey, out)
        return out

    def fetch_live_fx_rates(self, allow_network: bool = True) -> Dict[str, Any]:
        fxkey = f"fx_usd:{'1' if allow_network else '0'}"
        cached = self._macro_cache.get(fxkey)
        if cached is not None:
            return cached

        if allow_network:
            try:
                resp = httpx.get("https://open.er-api.com/v6/latest/USD", timeout=4.0)
                if resp.status_code == 200:
                    body = resp.json()
                    rates = body.get("rates") or {}
                    if "INR" in rates:
                        out = {
                            "base": "USD",
                            "updated_utc": body.get("time_last_update_utc", ""),
                            "rates": {
                                "USD": 1.0,
                                "INR": round(float(rates.get("INR", 84.5)), 2),
                                "EUR": round(float(rates.get("EUR", 0.92)), 4),
                                "GBP": round(float(rates.get("GBP", 0.79)), 4),
                                "CAD": round(float(rates.get("CAD", 1.39)), 4),
                                "MXN": round(float(rates.get("MXN", 20.1)), 2),
                            },
                            "source": "LIVE_API:open.er-api.com/v6/latest/USD",
                        }
                        self._macro_cache.set(fxkey, out)
                        return out
            except Exception:
                pass

        out = {
            "base": "USD",
            "updated_utc": "BASELINE",
            "rates": {"USD": 1.0, "INR": 84.50, "EUR": 0.92, "GBP": 0.79, "CAD": 1.39, "MXN": 20.10},
            "source": "BASELINE_FX_TABLE",
        }
        self._macro_cache.set(fxkey, out)
        return out

    def get_corridor_live_snapshot(
        self, origin_postal: str, dest_postal: str, allow_network: bool = True
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        orig_hub = self.resolve_postal_hub(origin_postal, allow_network=allow_network)
        dest_hub = self.resolve_postal_hub(dest_postal, allow_network=allow_network)
        route = self.fetch_live_highway_route(orig_hub, dest_hub, allow_network=allow_network)
        orig_weather = self.fetch_live_hub_weather(orig_hub["lat"], orig_hub["lon"], allow_network=allow_network)
        dest_weather = self.fetch_live_hub_weather(dest_hub["lat"], dest_hub["lon"], allow_network=allow_network)
        diesel = self.fetch_live_eia_diesel_benchmark(allow_network=allow_network)
        fx = self.fetch_live_fx_rates(allow_network=allow_network)

        live_feeds_connected = sum(
            1
            for s in (
                orig_hub["source"],
                route["source"],
                dest_weather["source"],
                diesel["source"],
                fx["source"],
            )
            if str(s).startswith("LIVE_API:")
        )
        return {
            "fetch_latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "live_feeds_connected": live_feeds_connected,
            "total_feeds": 5,
            "origin_hub": orig_hub,
            "destination_hub": dest_hub,
            "routing": route,
            "origin_weather": orig_weather,
            "destination_weather": dest_weather,
            "fuel_market": diesel,
            "fx_market": fx,
        }


live_logistics_api = LiveLogisticsApiService()
