"""Thermal hydrogenation engine against the JRC 2016 methanol plant.

    python examples/validate_thermal_jrc2016.py

Prints the comparison table of co2dash.validation_thermal. See
docs/VALIDATION_THERMAL.md for what each row does and does not show.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from co2dash.validation_thermal import (SOURCE, derived, format_table,  # noqa: E402
                                        validate_jrc2016)

if __name__ == "__main__":
    print(f"Reference: {SOURCE}\n")
    print("Derived from the published tables:")
    for k, v in derived().items():
        print(f"  {k:32s} {v:.6g}")
    print()
    rows = validate_jrc2016()
    print(format_table(rows))
    print()
    for r in rows:
        if r["note"]:
            print(f"- {r['quantity']}: {r['note']}")
