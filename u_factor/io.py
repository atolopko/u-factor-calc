import pandas as pd
import io
from typing import Union, Optional

REQUIRED_COLUMNS = {
    'timestamp': ['time', 'date', 'datetime', 'timestamp', 'date', 'time'],
    'indoor_temp': ['indoor_temp', 'temp_in', 't_in', 'inside_temp', 'thermostat temperature (c)', 'thermostat temperature (f)'],
    'outdoor_temp': ['outdoor_temp', 'temp_out', 't_out', 'outside_temp', 'outdoor temperature (c)', 'outdoor temperature (f)'],
    'heating_power': ['heating_power', 'power', 'heat_input', 'p_in']
}

def parse_ecobee_csv(df: pd.DataFrame, furnace_capacity_watts: float) -> pd.DataFrame:
    """
    Parses an Ecobee export CSV and converts runtime to power.
    """
    # Combine Date and Time
    if 'Date' in df.columns and 'Time' in df.columns:
        df['timestamp'] = pd.to_datetime(df['Date'] + ' ' + df['Time'])
    
    # Find heating columns (Heat Stage 1 (sec), auxHeat1, etc.)
    heat_cols = [c for c in df.columns if 'heat' in c.lower() and '(sec)' in c.lower()]
    
    if not heat_cols:
        # Try API format (auxHeat1)
        heat_cols = [c for c in df.columns if 'heat' in c.lower() and 'stage' not in c.lower()]
        
    if heat_cols:
        # Sum all stages
        total_runtime_sec = df[heat_cols].sum(axis=1)
        # Ecobee intervals are 5 minutes (300 seconds)
        # Power = (Runtime / 300) * Capacity
        df['heating_power'] = (total_runtime_sec / 300) * furnace_capacity_watts
    else:
        # If no heating columns found, warn or set to 0
        print("Warning: No heating runtime columns found in Ecobee data.")
        df['heating_power'] = 0
        
    return df

def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Renames columns to standard names based on known aliases.
    """
    df.columns = df.columns.str.lower().str.strip()
    rename_map = {}
    
    for standard_name, aliases in REQUIRED_COLUMNS.items():
        for alias in aliases:
            if alias in df.columns:
                rename_map[alias] = standard_name
                break
    
    return df.rename(columns=rename_map)

def validate_schema(df: pd.DataFrame):
    """
    Checks if required columns are present.
    """
    missing = [col for col in REQUIRED_COLUMNS.keys() if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Found: {df.columns.tolist()}")

def load_data(data: Union[str, pd.DataFrame], format: Optional[str] = None) -> pd.DataFrame:
    """
    Loads data from various sources into a standardized DataFrame.
    
    Args:
        data: File path (str), JSON string (str), or DataFrame.
        format: 'csv' or 'json' if data is a path/string. Auto-detected if None.
    """
    if isinstance(data, pd.DataFrame):
        df = data.copy()
    elif isinstance(data, str):
        # Check if it's a file path or raw string
        is_file = False
        try:
            with open(data, 'r'):
                is_file = True
        except (OSError, FileNotFoundError):
            pass

        if is_file:
            if format == 'csv' or data.endswith('.csv'):
                df = pd.read_csv(data)
                # Check for Ecobee signature columns
                if 'Heat Stage 1 (sec)' in df.columns or 'auxHeat1' in df.columns:
                    # We need furnace capacity to convert. 
                    # For now, we can't auto-convert without user input.
                    # This logic should be handled by the caller or we add a param.
                    pass
            elif format == 'json' or data.endswith('.json'):
                df = pd.read_json(data)
            else:
                # Try CSV then JSON
                try:
                    df = pd.read_csv(data)
                except:
                    df = pd.read_json(data)
        else:
            # Treat as raw string
            if format == 'json' or data.strip().startswith('{') or data.strip().startswith('['):
                df = pd.read_json(io.StringIO(data))
            else:
                df = pd.read_csv(io.StringIO(data))
    else:
        raise TypeError("Data must be a file path, JSON string, or pandas DataFrame")

    df = normalize_columns(df)
    validate_schema(df)
    
    # Ensure timestamp is datetime
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
    return df
