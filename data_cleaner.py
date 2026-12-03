
import json
import math
from datetime import datetime


def clean_number(value):
    if value is None:
        return None

    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float)):
        return None

    if not math.isfinite(value):
        return None

    return value


def clean_message(message):
    data = message["data"]

    timestamp = datetime.strptime(
        data["# Date and time"],
        "%Y-%m-%d %H:%M:%S.%f"
    )

    cleaned = {
        "turbine_id": message["turbine_id"],
        "row_id": message["# row"],
        "timestamp": timestamp.isoformat(),
        "wind_speed": clean_number(
            data.get("Wind speed (m/s)")
        ),
        "energy_export": clean_number(
            data.get("Energy Export (kWh)")
        ),
        "power": clean_number(
            data.get("Power (kW)")
        )
    }

    return cleaned


if __name__ == "__main__":
    example = {
        "turbine_id": "T103",
        "# row": 25,
        "data": {
            "# Date and time": "2026-11-22 23:09:23.053",
            "Wind speed (m/s)": 7.054,
            "Energy Export (kWh)": 0.0,
            "Power (kW)": -16.65
        }
    }

    result = clean_message(example)
    print(json.dumps(result, indent=4))
