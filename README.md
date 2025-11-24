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

### Using Propane Consumption (Most Accurate!)

If you heat with propane (or other fuel), using **actual fuel consumption** is the most accurate method:

**Why This Is Better:**
- Measures **total energy delivered** to your home
- Includes ALL propane appliances (furnace, water heater, dryer, stove)
- No need to estimate duct losses or furnace efficiency
- Based on real consumption, not estimated runtime

**How It Works:**
1. Note your propane tank level at the start of a period (e.g., Nov 1)
2. Note the level at the end (e.g., Nov 30)
3. Calculate gallons consumed
4. Provide this to the calculator with `--propane-gallons`

**Important Notes:**
- ✅ **Include all indoor propane use**: Even water heaters and dryers contribute heat to your home
- ✅ **Longer periods are better**: 2-4 weeks minimum for accurate averaging
- ❌ **Exclude outdoor use**: BBQ grills, patio heaters (if on same tank)
- 💡 **Tank readings**: Most tanks have a gauge (10%, 20%, etc.). For a 500-gallon tank at 40% = 200 gallons

**Energy Conversion:**
- 1 gallon propane = 91,500 BTU
- The tool automatically calculates average BTU/hr over your date range

**Example:**
```bash
# You used 150 gallons from Nov 1-30
uv run u-factor-calc data.csv -af 2000 \
  --propane-gallons 150 \
  --begin "2025-11-01" --end "2025-11-30"
```

This calculates: 150 gal × 91,500 BTU/gal ÷ 720 hours = 19,063 BTU/hr average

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

### Important: Furnace Capacity and Duct Losses

The furnace capacity value should represent the **heat actually delivered to the conditioned space**, not just the furnace's nameplate rating.

**Key Considerations:**

1.  **Ducts in Conditioned Space**: Use the furnace's rated output capacity (e.g., 80,000 BTU/hr).

2.  **Ducts in Unconditioned Space** (attic, crawlspace, garage): You must account for duct losses:
    *   Typical duct losses: 15-30% depending on insulation, sealing, and duct run length
    *   **Recommended approach**: Use 70-85% of rated capacity
    *   *Example*: For an 80,000 BTU/hr furnace with ducts in an unconditioned attic, use 56,000-68,000 BTU/hr

3.  **Why This Matters**: 
    *   The U-factor calculation assumes all measured power reaches the living space
    *   Overestimating delivered heat leads to an inflated U-factor (home appears less efficient)
    *   Underestimating leads to an artificially low U-factor (home appears more efficient)

4.  **Calibration Tips**:
    *   Compare results to expected values for your home's construction type
    *   Try different capacity values and check which gives the most reasonable U-factor
    *   Look for consistent R² values across different date ranges
    *   The intercept value can indicate baseline losses (should be relatively small)

**Example**: If your 80,000 BTU/hr furnace has ducts in an unconditioned attic with R-6 insulation, start with ~60,000 BTU/hr (75% efficiency) and adjust based on results.

### Using State-Change Logs (Event Data)

If you have a log of state changes (e.g., `timestamp`, `hvac_state`), you can convert this to heating power using the `parse_state_history` helper.

```python
from u_factor import parse_state_history

# Data: timestamp, hvac_state (e.g., "idle", "heat stage 1")
# Furnace Output: 80,000 BTU/hr
power_df = parse_state_history(my_event_df, furnace_btu_hr=80000, freq='1h')
```

## Choosing Resampling Frequency

When working with event logs (e.g., thermostat runtime data), the `resampling_frequency` determines the time interval over which power and temperature are averaged before regression.

*   **Default**: `1h` (1 hour). This is generally a good starting point.
*   **Considerations**:
    *   **Cycling Rate**: If your heater cycles 1-2 times per hour, a `1h` frequency captures the average behavior well.
    *   **Thermal Mass**: Buildings have thermal mass (lag). High-frequency data (e.g., 5 min) might show power spikes without immediate temperature changes, adding noise to the regression. Averaging over 1 hour or more smooths this out.
    *   **Data Quantity**: If you have very limited data (e.g., only 6 hours), a shorter frequency (e.g., `30min`) might provide more data points for the regression, but be careful of the noise mentioned above.
    *   **Recommendation**: Start with `1h`. If you have weeks of data, you could even try `1d` (daily averages) to remove diurnal solar effects.

## Understanding the Results

### The Regression Model

The U-factor calculation uses linear regression on this relationship:

```
Heating_Power = U × Area × ΔT + Intercept
```

Where:
- **Heating_Power**: Measured power delivered to your home (Watts)
- **U**: U-factor (W/m²K) - what we're solving for
- **Area**: Your home's surface area (m²)
- **ΔT**: Temperature difference (Indoor - Outdoor, in °C or K)
- **Intercept**: Y-intercept of the regression line (Watts)

### Interpreting the Intercept

The intercept represents **power consumption that doesn't scale with temperature difference**. In an ideal model, this should be **zero** because heat loss is proportional to ΔT.

**What causes a non-zero intercept:**

1. **Internal Heat Gains** (causes negative intercept):
   - Appliances, lights, people, pets generate heat (~50-200W typical)
   - Solar gain through windows
   - These reduce heating need, creating a negative intercept

2. **Air Infiltration** (causes positive intercept):
   - Air leaks create baseline heat loss less dependent on ΔT
   - Relatively constant regardless of temperature difference

3. **Measurement Errors**:
   - Incorrect furnace capacity estimate
   - Temperature sensor placement issues
   - Unaccounted duct losses

**Rule of Thumb:**
- **Small intercept** (±100W): Good model calibration ✓
- **Small negative** (-50W to -100W): Ideal - accounts for internal gains ✓✓
- **Large magnitude** (>500W): Model problems - check furnace capacity

**Example from your data:**
- 75,000 BTU @ 100% efficiency → Intercept = -1,111W (too large, overestimated capacity)
- 75,000 BTU @ 67% efficiency → Intercept = -28W (excellent, well-calibrated!)

The small negative intercept suggests ~28W of internal heat gains, which is very reasonable for a home.

### R² (R-Squared) Value

The R² value indicates how well the linear model fits your data:
- **0.0-0.3**: Poor fit - data is noisy or model doesn't capture behavior
- **0.3-0.7**: Moderate fit - typical for real-world home data
- **0.7-1.0**: Good fit - clean data with minimal confounding factors

**Low R² doesn't mean bad results!** Real homes have many factors affecting heating:
- Solar gain (south-facing windows)
- Wind effects
- Occupancy patterns
- Thermostat setbacks

A U-factor with R²=0.1 can still be accurate if the intercept is small and the date range is appropriate.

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

### CLI Usage

The package includes a command-line interface for easy calculation.

```bash
# Basic usage with Ecobee data (Area in sq feet)
uv run u-factor-calc data.csv -af 2000 -b 75000

# Using actual propane consumption (MOST ACCURATE!)
uv run u-factor-calc data.csv -af 2000 \
  --propane-gallons 150 \
  --begin "2025-11-01" --end "2025-11-30"

# Account for duct losses (ducts in unconditioned space)
uv run u-factor-calc data.csv -af 2000 -b 75000 --duct-efficiency 75

# Filter by date range
uv run u-factor-calc data.csv -af 2000 -b 75000 --begin "2025-11-01" --end "2025-11-15"

# Complete example with all options
uv run u-factor-calc data.csv -af 2000 -b 75000 --duct-efficiency 67 \
  --begin "2025-11-14" --end "2025-11-25" -B -s VT

# See all options
uv run u-factor-calc --help
```

**Choosing Your Method:**
- **Propane/Fuel Consumption**: Most accurate - use if you have tank readings
- **Furnace BTU + Duct Efficiency**: Good estimate - use if you only have thermostat data
- **Furnace BTU only**: Least accurate - may overestimate U-factor

**Duct Efficiency Tips:**
- `100` (default): Ducts entirely in conditioned space
- `85-90`: Well-insulated ducts in unconditioned space
- `70-80`: Typical ducts in attic/crawlspace
- `60-70`: Poorly insulated or leaky ducts

**Visualizing the Regression:**

View the regression analysis to understand the model fit:

```bash
# Display interactive plot
uv run u-factor-calc data.csv -af 2000 -b 75000 --duct-efficiency 67 -p

# Save plot to file
uv run u-factor-calc data.csv -af 2000 -b 75000 --duct-efficiency 67 --plot-output regression.png
```

The regression plot shows:
- **Left panel**: Scatter plot of heating power vs temperature difference with fitted line
  - Each point represents one time period (e.g., 1 hour)
  - Red line shows the linear regression fit
  - Equation and R² value displayed
- **Right panel**: Residual plot showing prediction errors
  - Points should be randomly scattered around zero
  - Patterns indicate model issues (e.g., non-linear effects, solar gain)

### Visualizing Data

Use the visualization script to explore your data and identify good date ranges:

```bash
# Display interactive plot
uv run python visualize.py data.csv

# Save plot to file
uv run python visualize.py data.csv -o plot.png

# With furnace capacity (shows actual power)
uv run python visualize.py data.csv -b 75000 -o plot.png
```

The plot shows indoor/outdoor temperatures and heating periods, allowing you to:
- Identify periods with stable conditions
- Avoid periods with unusual weather or solar gain
- Select date ranges for more accurate U-factor calculations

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
