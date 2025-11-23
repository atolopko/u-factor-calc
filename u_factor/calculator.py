import pandas as pd
import numpy as np
import pint

ureg = pint.UnitRegistry()

def calculate_u_factor(
    df: pd.DataFrame, 
    surface_area: float, 
    surface_area_unit: str = 'meter**2',
    temp_unit: str = 'degC',
    power_unit: str = 'watt'
) -> dict:
    """
    Calculates the U-factor based on time-series data.
    
    Args:
        df: DataFrame containing 'indoor_temp', 'outdoor_temp', 'heating_power'.
        surface_area: The surface area of the building envelope.
        surface_area_unit: Unit of the surface area (default: 'meter**2').
        temp_unit: Unit of the temperature columns (default: 'degC').
        power_unit: Unit of the power column (default: 'watt').
        
    Returns:
        Dictionary containing the calculated U-factor and R-value with units.
    """
    
    # Create Quantity objects
    area = surface_area * ureg(surface_area_unit)
    
    # We calculate the mean values for a steady-state approximation
    # In a real dynamic scenario, this is more complex, but for this task
    # we assume average conditions or a long enough period for averaging.
    
    avg_in = df['indoor_temp'].mean()
    avg_out = df['outdoor_temp'].mean()
    avg_power = df['heating_power'].mean()
    
    # Handle Temperature units carefully (delta vs absolute)
    # For difference, we can just subtract if they are same scale.
    # But to be safe with pint:
    t_in = ureg.Quantity(avg_in, temp_unit)
    t_out = ureg.Quantity(avg_out, temp_unit)
    
    # Calculate Delta T
    # Note: Pint handles temperature differences slightly differently depending on version,
    # but subtracting two absolute temperatures gives a delta.
    delta_t = t_in - t_out
    
    power = avg_power * ureg(power_unit)
    
    # Formula: U = P / (A * delta_t)
    # Check for zero division
    if delta_t.magnitude == 0:
        raise ValueError("Average indoor and outdoor temperatures are identical. Cannot calculate U-factor.")
        
    u_factor = power / (area * delta_t)
    
    # R-value is inverse
    r_value = 1 / u_factor
    
    return {
        'u_factor': u_factor,
        'u_factor_si': u_factor.to('watt / meter**2 / kelvin'),
        'u_factor_imperial': u_factor.to('BTU / hour / foot**2 / delta_degF'),
        'r_value': r_value,
        'r_value_si': r_value.to('meter**2 * kelvin / watt'),
        'r_value_imperial': r_value.to('hour * foot**2 * delta_degF / BTU')
    }
