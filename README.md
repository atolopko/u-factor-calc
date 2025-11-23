# U-Factor Calculator

A Python tool to calculate the U-factor (thermal transmittance) of a building envelope using empirical data.

## Input Data Schema

The calculator expects time-series data containing indoor temperature, outdoor temperature, and heating power.

### Required Columns

| Logical Name | Accepted Aliases (Case-insensitive) | Description | Default Unit |
| :--- | :--- | :--- | :--- |
| **Timestamp** | `timestamp`, `time`, `date`, `datetime` | Date and time of the observation | - |
| **Indoor Temp** | `indoor_temp`, `temp_in`, `t_in`, `inside_temp` | Indoor air temperature | °C |
| **Outdoor Temp** | `outdoor_temp`, `temp_out`, `t_out`, `outside_temp` | Outdoor air temperature | °C |
| **Heating Power** | `heating_power`, `power`, `heat_input`, `p_in` | Power supplied to heat the space | Watts |

### Supported Formats

- **CSV**: Comma-separated values.
- **JSON**: List of records or key-value pairs.
- **Pandas DataFrame**: A pre-loaded DataFrame object.

### Example Data (CSV)
```csv
timestamp,indoor_temp,outdoor_temp,heating_power
2023-01-01 00:00,20.5,-1.2,1200
2023-01-01 01:00,20.4,-1.5,1250
...
```

## Obtaining Heating Power Data

The `heating_power` (in Watts) represents the energy rate supplied to the home. Here are common ways to estimate it:

1.  **Smart Thermostats (Runtime Method)**:
    *   Many thermostats (Ecobee, Nest) provide data on "Furnace Runtime" (e.g., 15 minutes per hour).
    *   Multiply the **Runtime Fraction** (15/60 = 0.25) by your furnace's **Rated Output Capacity** (e.g., 80,000 BTU/hr ≈ 23,400 Watts).
    *   *Example*: `0.25 * 23,400 W = 5,850 W` average power for that hour.

2.  **Energy Meters**:
    *   For electric heating, a whole-home energy monitor (like Sense or Emporia) can measure the specific circuit wattage.

3.  **Fuel Usage**:
    *   For gas/oil, you can estimate average power over a billing period by converting total fuel volume to kWh (or Watts average) and dividing by hours.

### Obtaining Data from Ecobee Thermostats

1.  **Login**: Go to [ecobee.com](https://www.ecobee.com) and log in.
2.  **Navigate**: Go to **Home IQ** -> **System Monitor** -> **Download Data**.
3.  **Select Date Range**: Choose a period with significant heating activity (e.g., last month).
4.  **Download**: This will save a CSV file.
5.  **Columns**: Look for `Heat Stage 1 (sec)` (or `auxHeat1`).
    *   **Runtime**: The values are usually in seconds per 5-minute interval (0 to 300).
    *   **Conversion**: The calculator needs **Power (Watts)**, not seconds.
    *   **Formula**: `Power = (Heat Stage 1 (sec) / 300) * Furnace_Capacity_Watts`

*Note: The `u_factor` package includes a helper to process Ecobee files directly if you provide the furnace capacity.*

### Using State-Change Logs (Event Data)

If you have a log of state changes (e.g., `timestamp`, `hvac_state`), you can convert this to heating power using the `parse_state_history` helper.

```python
from u_factor import parse_state_history

# Data: timestamp, hvac_state (e.g., "idle", "heat stage 1")
# Furnace Output: 80,000 BTU/hr
power_df = parse_state_history(my_event_df, furnace_btu_hr=80000, freq='1h')
```

## Note on "Heater Off" Periods
If the heater is not operating, the `heating_power` should be **0**.
*   **Current Limitation**: This calculator relies on the **Energy Balance Method** ($U = P / (A \cdot \Delta T)$).
*   If you provide data where the heater is mostly off (and the house is cooling down), the calculated U-factor will be incorrect (approaching zero) because this specific formula assumes the temperature is being *maintained* by the power input.
*   **Best Practice**: Use data averaged over long periods (days/weeks) or periods where the temperature is relatively stable.

## Benchmarking

The tool includes a benchmarking module to compare your calculated U-factor against typical existing homes in your Climate Zone.

```python
from u_factor.benchmark import get_benchmark_comparison

# Compare your result (e.g., 0.5 W/m^2K) for a home in New York
benchmark = get_benchmark_comparison(0.5, state="NY")

print(f"Climate Zone: {benchmark['climate_zone']}")
print(f"Percentile: {benchmark['percentile']:.1f}% (Lower is better)")
print(f"Rating: {benchmark['interpretation']}")
```

### Data Sources
The benchmark distributions are estimated based on:
1.  **IECC Climate Zones**: Mapped from State.
    *   [DOE/PNNL Climate Zone Map](https://basc.pnnl.gov/images/iecc-climate-zone-map)
2.  **Typical Values**: Derived from historical code requirements (IECC 2009/2012) and general existing building stock estimates (NREL/RESNET data).
    *   [RESNET 2019 Trends Report](https://www.resnet.us/articles/trends-in-hers-rated-homes/)
    *   [NREL Building Component Library](https://bcl.nrel.gov/)
    *   [IECC 2009 Prescriptive Requirements](https://codes.iccsafe.org/content/IECC2009/chapter-4-residential-energy-efficiency)
    *   *Note*: These are approximations for context, not rigorous statistical surveys.

## Usage

### Installation

```bash
pip install -r requirements.txt
```

### Python API

```python
import pandas as pd
from u_factor.calculator import calculate_u_factor
from u_factor.io import load_data

# 1. Load Data
# Auto-detects format (CSV/JSON) and normalizes column names
df = load_data('data.csv')

# 2. Calculate U-Factor
# Requires the surface area of the building envelope (e.g., walls + roof + windows)
# You can specify units for area, temperature, and power if they differ from defaults.
results = calculate_u_factor(
    df, 
    surface_area=100, 
    surface_area_unit='meter**2',  # Optional, default is m²
    temp_unit='degC',              # Optional, default is °C
    power_unit='watt'              # Optional, default is Watts
)

# 3. Access Results
print(f"U-Factor (SI): {results['u_factor_si']}")
print(f"R-Value (Imperial): {results['r_value_imperial']}")
```

## Units

The calculator uses `pint` for unit handling.
- **SI Output**: `watt / meter**2 / kelvin`
- **Imperial Output**: `BTU / hour / foot**2 / delta_degF`
