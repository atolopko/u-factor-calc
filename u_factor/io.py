import pandas as pd
import io
from typing import Union, Optional

REQUIRED_COLUMNS = {
    'timestamp': ['time', 'date', 'datetime', 'timestamp'],
    'indoor_temp': ['indoor_temp', 'temp_in', 't_in', 'inside_temp', 'thermostat temperature (c)', 'thermostat temperature (f)', 'current temp (f)', 'current temp (c)'],
    'outdoor_temp': ['outdoor_temp', 'temp_out', 't_out', 'outside_temp', 'outdoor temperature (c)', 'outdoor temperature (f)', 'outdoor temp (f)', 'outdoor temp (c)'],
    'heating_power': ['heating_power', 'power', 'heat_input', 'p_in']
}

def parse_ecobee_csv(df: pd.DataFrame, furnace_capacity_watts: float) -> pd.DataFrame:
    """
    Parses an Ecobee export CSV and converts runtime to power.
    """
    # Note: Date/Time merging is now handled in load_data/normalize
    
    # Find heating columns (Heat Stage 1 (sec), auxHeat1, etc.)
    # We look for the normalized names or original names
    heat_cols = [c for c in df.columns if 'heat' in c.lower() and '(sec)' in c.lower()]
    
    if not heat_cols:
        # Try API format (auxHeat1)
        heat_cols = [c for c in df.columns if 'heat' in c.lower() and 'stage' not in c.lower() and 'set' not in c.lower()]
        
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
    # Create a copy to avoid modifying original if needed
    df = df.copy()
    
    # Handle Date and Time merge before normalization if they exist separately
    # Check case-insensitive
    col_map = {c.lower(): c for c in df.columns}
    if 'date' in col_map and 'time' in col_map and 'timestamp' not in col_map:
        try:
            date_col = col_map['date']
            time_col = col_map['time']
            df['timestamp'] = pd.to_datetime(df[date_col].astype(str) + ' ' + df[time_col].astype(str))
        except Exception as e:
            print(f"Warning: Could not merge Date and Time columns: {e}")

    # Normalize column names
    df.columns = df.columns.str.lower().str.strip()
    rename_map = {}
    
    for standard_name, aliases in REQUIRED_COLUMNS.items():
        # If the standard name is already there, skip
        if standard_name in df.columns:
            continue
            
        for alias in aliases:
            if alias in df.columns:
                rename_map[alias] = standard_name
                break
    
    return df.rename(columns=rename_map)

def validate_schema(df: pd.DataFrame, required_columns: Optional[list] = None):
    """
    Checks if required columns are present.
    """
    if required_columns is None:
        required_columns = list(REQUIRED_COLUMNS.keys())
        
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        # Relax validation: if we have 'hvac_state' or 'heat stage 1 (sec)' (which might be mapped to heating_power), we might be okay.
        # But normalize_columns should have mapped 'heat stage 1 (sec)' to 'heating_power' if it existed.
        raise ValueError(f"Missing required columns: {missing}. Found: {df.columns.tolist()}")

def load_data(data: Union[str, pd.DataFrame], format: Optional[str] = None, required_columns: Optional[list] = None) -> pd.DataFrame:
    """
    Loads data from various sources into a standardized DataFrame.
    
    Args:
        data: File path (str), JSON string (str), or DataFrame.
        format: 'csv' or 'json' if data is a path/string. Auto-detected if None.
        required_columns: List of columns that must be present. Defaults to standard set.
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
                try:
                    # Try reading with comment support first
                    df = pd.read_csv(data, comment='#', index_col=False)
                except pd.errors.ParserError:
                    # If that fails, try to find the header row
                    # Read first 50 lines to find header
                    with open(data, 'r') as f:
                        lines = [f.readline() for _ in range(50)]
                    
                    header_row = 0
                    # Look for a line containing "Date" and "Time" or "timestamp"
                    for i, line in enumerate(lines):
                        lower_line = line.lower()
                        if ('date' in lower_line and 'time' in lower_line) or 'timestamp' in lower_line:
                            header_row = i
                            break
                    
                    df = pd.read_csv(data, header=header_row, index_col=False)
                    
            elif format == 'json' or data.endswith('.json'):
                df = pd.read_json(data)
            else:
                # Try CSV then JSON
                try:
                    df = pd.read_csv(data, comment='#', index_col=False)
                except:
                    df = pd.read_json(data)
        else:
            # Treat as raw string
            if format == 'json' or data.strip().startswith('{') or data.strip().startswith('['):
                df = pd.read_json(io.StringIO(data))
            else:
                df = pd.read_csv(io.StringIO(data), comment='#', index_col=False)
    else:
        raise TypeError("Data must be a file path, JSON string, or pandas DataFrame")

    df = normalize_columns(df)
    
    # If we have heating_power (mapped from Heat Stage 1), but it's actually runtime in seconds,
    # we need to know this. 
    # normalize_columns maps 'heat stage 1 (sec)' -> 'heating_power'.
    # But the values are still seconds.
    # The CLI needs to handle this conversion if it detects it's an Ecobee file or similar.
    # We can't easily distinguish "Watts" from "Seconds" just by the column name 'heating_power' after normalization.
    # 
    # Strategy: 
    # If we mapped from a runtime column, we should probably keep a flag or handle it in CLI.
    # Or, we don't map 'heat stage 1 (sec)' to 'heating_power' in normalize_columns, 
    # but let the CLI handle it.
    # 
    # Let's REMOVE 'heat stage 1 (sec)' from REQUIRED_COLUMNS['heating_power'] mapping 
    # so we can detect it in CLI.
    
    validate_schema(df, required_columns=required_columns)
    
    # Ensure timestamp is datetime
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
    return df
