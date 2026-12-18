"""Transparent cost and environmental calculations used by APIs and reports."""

from dataclasses import dataclass


@dataclass
class CostInputs:
    distance_km: float
    empty_distance_km: float
    mileage_empty: float = 4.5
    mileage_loaded: float = 4.0
    diesel_price: float = 95
    tolls: float = 0
    loading: float = 500
    unloading: float = 500
    waiting_hours: float = 0
    waiting_rate: float = 250
    driver_allowance: float = 0
    maintenance_per_km: float = 2.2
    platform_fee: float = 0


def costs(x: CostInputs, revenue: float = 0):
    fuel = (x.distance_km / x.mileage_loaded) * x.diesel_price
    empty = (
        x.empty_distance_km / x.mileage_empty
    ) * x.diesel_price + x.empty_distance_km * x.maintenance_per_km
    variable = (
        fuel
        + x.tolls
        + x.loading
        + x.unloading
        + x.waiting_hours * x.waiting_rate
        + x.driver_allowance
        + x.distance_km * x.maintenance_per_km
        + x.platform_fee
    )
    contribution = revenue - variable
    return {
        "revenue": round(revenue, 2),
        "loaded_fuel_cost": round(fuel, 2),
        "empty_return_cost": round(empty, 2),
        "variable_expenses": round(variable, 2),
        "contribution": round(contribution, 2),
        "incremental_benefit": round(contribution + empty, 2),
    }


def emissions(distance_km, mileage_kmpl, factor_kg_per_litre=2.68):
    return round(distance_km / mileage_kmpl * factor_kg_per_litre, 2)
