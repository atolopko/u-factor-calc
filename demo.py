import pandas as pd
import numpy as np
from u_factor.io import load_data
from u_factor.calculator import calculate_u_factor
from u_factor.event_parser import parse_state_history

def main():
    print("--- U-Factor Calculator Demo ---\n")

    # 1. Create Synthetic Event Log (Heater cycling)
    # 4 hours of data: 15 mins ON, 45 mins OFF per hour (25% Duty Cycle)
    print("1. Generating synthetic event log...")
    timestamps = []
    states = []
    start_time = pd.Timestamp('2023-01-01 00:00:00')
    
    for hour in range(4):
        # ON at start of hour
        timestamps.append(start_time + pd.Timedelta(hours=hour))
        states.append('heat')
        # OFF at 15 mins past hour
        timestamps.append(start_time + pd.Timedelta(hours=hour, minutes=15))
        states.append('idle')
        
    events_df = pd.DataFrame({'timestamp': timestamps, 'hvac_state': states})
    print(f"   Created {len(events_df)} state change events.")
    print(events_df.head())

    # 2. Parse Events to Power Data
    print("2. Parsing events to heating power...")
    furnace_btu = 100000  # 100k BTU/hr
    # This returns hourly average power
    power_df = parse_state_history(events_df, furnace_btu_hr=furnace_btu, freq='1h')
    print(power_df.head())

    # 3. Create Temperature Data (Hourly)
    print("\n3. Generating temperature data...")
    # Create hourly timestamps matching the power data
    temp_df = pd.DataFrame({
        'timestamp': pd.date_range(start='2023-01-01 00:00:00', periods=4, freq='h'),
        'indoor_temp': [20, 20, 20, 20],   # Constant 20C
        'outdoor_temp': [0, 0, 0, 0]       # Constant 0C
    })
    print(temp_df.head())
    
    # 4. Merge Data
    print("4. Merging data...")
    # Merge on timestamp (ensure types match)
    full_df = pd.merge(temp_df, power_df, on='timestamp', how='left').fillna(0)
    print(full_df)

    # 5. Calculate U-Factor (Constant Conditions)
    print("\n5. Calculating U-Factor (Constant Conditions)...")
    # Expected:
    # Power = 25% of 100k BTU/hr = 25,000 BTU/hr
    # 25,000 BTU/hr = ~7327 Watts
    # Delta T = 20 K
    # Area = 100 m^2
    # U = 7327 / (100 * 20) = 3.66 W/m^2K
    
    results = calculate_u_factor(full_df, surface_area=100)
    
    print("\n--- Results (Constant) ---")
    print(f"Calculated U-Factor (SI): {results['u_factor_si']}")
    print(f"Calculated R-Value (Imperial): {results['r_value_imperial']}")
    print(f"R-Squared: {results['r_squared']:.4f}")
    print(f"Intercept: {results['intercept']:.2f} Watts")
    
    expected_u = (0.25 * furnace_btu * 0.293071) / (100 * 20)
    print(f"\nExpected U: {expected_u:.4f}")
    print(f"Actual U:   {results['u_factor_si'].magnitude:.4f}")

    # 5b. Verify Regression with Variable Data
    print("\n5b. Verifying Regression with Variable Data...")
    # Scenario:
    # Area = 100 m2
    # True U = 2.0 W/m2K
    # Slope should be U * Area = 200 W/K
    # Data points:
    # dT=10 -> P=2000
    # dT=20 -> P=4000
    # dT=30 -> P=6000
    
    var_df = pd.DataFrame({
        'indoor_temp': [20, 20, 20],
        'outdoor_temp': [10, 0, -10], # Deltas: 10, 20, 30
        'heating_power': [2000, 4000, 6000]
    })
    
    var_results = calculate_u_factor(var_df, surface_area=100)
    print(f"Variable Data U-Factor: {var_results['u_factor_si']}")
    print(f"Variable Data R-Squared: {var_results['r_squared']:.4f}")
    
    if abs(var_results['u_factor_si'].magnitude - 2.0) < 0.01:
        print("SUCCESS: Regression correctly identified U-factor from variable data.")
    else:
        print("FAILURE: Regression result incorrect.")

    # 6. Benchmark Results
    print("\n6. Benchmarking Results...")
    from u_factor.benchmark import get_benchmark_comparison
    
    # Example: Compare against typical home in NY (Zone 4/5)
    u_val = results['u_factor_si'].magnitude
    state = "NY"
    
    bench = get_benchmark_comparison(u_val, state=state)
    
    print(f"Location: State {state} -> Climate Zone {bench['climate_zone']}")
    print(f"Your U-Factor: {u_val:.2f}")
    print(f"Typical Median: {bench['typical_median']:.2f}")
    print(f"Percentile: {bench['percentile']:.1f}% ({bench['interpretation']})")

if __name__ == "__main__":
    main()
