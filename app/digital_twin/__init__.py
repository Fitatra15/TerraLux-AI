"""Mission 1.7 — Digital Twin package.

A deterministic, owner-isolated farm simulation. All simulated outputs carry the
``SIMULATED`` status; inputs keep their own provenance label (REAL soil/climate/EO
evidence, ESTIMATED reference parameters, UNAVAILABLE missing external data). The twin
never emits carbon-credit or certification claims.
"""
from app.digital_twin.assumptions import build_assumptions, SCENARIO_TYPES
from app.digital_twin.simulator import run_scenario, compare_scenarios

__all__ = ["build_assumptions", "run_scenario", "compare_scenarios", "SCENARIO_TYPES"]
