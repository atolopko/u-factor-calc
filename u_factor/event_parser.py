import pandas as pd
import numpy as np

def parse_state_history(
    df: pd.DataFrame, 
    furnace_btu_hr: float, 
    freq: str = '1h'
) -> pd.DataFrame:
    """
    Converts a log of state changes (timestamp, state) into time-series heating power.
    
    Args:
        df: DataFrame with 'timestamp' and 'hvac_state' (values like 'heat', 'idle').
        furnace_btu_hr: The rated output of the furnace in BTU/hr.
        freq: The frequency to resample to (default '1h').
        
    Returns:
        DataFrame with 'timestamp' and 'heating_power' (Watts).
    """
    # Convert BTU/hr to Watts
    # 1 BTU/hr = 0.293071 Watts
    furnace_watts = furnace_btu_hr * 0.293071
    
    # Ensure timestamp is datetime and sorted
    df = df.copy()
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.sort_values('timestamp')
    
    # Calculate duration of each state
    # Shift timestamp to get end time of each interval
    df['end_time'] = df['timestamp'].shift(-1)
    
    # Fill the last end_time (optional: assume it lasts until now or drop last row)
    # For this helper, we'll drop the last open-ended interval or assume a small duration
    df = df.dropna(subset=['end_time'])
    
    df['duration'] = (df['end_time'] - df['timestamp']).dt.total_seconds()
    
    # Identify heating intervals
    # Assume state contains 'heat' (case insensitive)
    df['is_heating'] = df['hvac_state'].str.lower().str.contains('heat')
    
    # Calculate energy (Joules) for each interval: Watts * Seconds
    df['energy_joules'] = np.where(df['is_heating'], furnace_watts * df['duration'], 0)
    
    # Resample to fixed frequency
    # We need to expand this to a time series. 
    # A simple way is to set the index to timestamp and resample 'energy_joules' summing it up.
    # However, a state might cross a resampling boundary (e.g. 1:50 to 2:10).
    # Precise resampling is complex. 
    # Simplified approach: Assign the energy to the start timestamp and resample.
    # Better approach for "average power": 
    # 1. Create a high-frequency series (e.g. 1 min) or 
    # 2. Use specialized library. 
    # Let's use a simplified "assign to start" for now, but note the edge case.
    
    # Actually, let's do a slightly better approximation:
    # We want average power over the hour.
    # Sum of Energy (Joules) in that hour / 3600 seconds = Average Watts.
    
    resampled = df.set_index('timestamp').resample(freq)['energy_joules'].sum()
    
    # Convert Energy Sum back to Average Power
    # Power (W) = Energy (J) / Time (s)
    seconds_in_interval = pd.to_timedelta(freq).total_seconds()
    avg_power = resampled / seconds_in_interval
    
    result = pd.DataFrame({
        'heating_power': avg_power
    }).reset_index()
    
    return result
