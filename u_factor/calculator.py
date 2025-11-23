import pandas as pd
import numpy as np
import pint
from scipy import stats

ureg = pint.UnitRegistry()

def calculate_u_factor(
    df: pd.DataFrame, 
    surface_area: float, 
    surface_area_unit: str = 'meter**2',
    temp_unit: str = 'degC',
    power_unit: str = 'watt'
) -> dict:
    """
    Calculates the U-factor based on time-series data using Linear Regression.
    
    Performs a linear regression of Heating Power vs (Indoor - Outdoor Temp).
    Slope = U * Area
    U = Slope / Area
    
    Args:
        df: DataFrame containing 'indoor_temp', 'outdoor_temp', 'heating_power'.
        surface_area: The surface area of the building envelope.
        surface_area_unit: Unit of the surface area (default: 'meter**2').
        temp_unit: Unit of the temperature columns (default: 'degC').
        power_unit: Unit of the power column (default: 'watt').
        
    Returns:
        Dictionary containing:
        - 'u_factor': Calculated U-factor (Quantity)
        - 'u_factor_si': U-factor in SI units
        - 'u_factor_imperial': U-factor in Imperial units
        - 'r_value': Calculated R-value (Quantity)
        - 'r_value_si': R-value in SI units
        - 'r_value_imperial': R-value in Imperial units
        - 'r_squared': The R-squared value of the regression (0 to 1)
        - 'intercept': The y-intercept of the regression (Watts)
    """
    
    # Create Quantity objects for Area
    area = surface_area * ureg(surface_area_unit)
    
    # Prepare data for regression
    # X = Delta T (Indoor - Outdoor)
    # Y = Heating Power
    
    # Ensure we are working with numeric types
    df_clean = df.dropna(subset=['indoor_temp', 'outdoor_temp', 'heating_power']).copy()
    
    # Calculate Delta T (assuming units are consistent as passed in args)
    # If units are mixed in the DF, they should be normalized before calling this,
    # or we handle it here. Assuming inputs are raw numbers in 'temp_unit'.
    
    delta_t_values = df_clean['indoor_temp'] - df_clean['outdoor_temp']
    power_values = df_clean['heating_power']
    
    if len(df_clean) < 2:
        raise ValueError("Not enough data points for regression (need at least 2).")

    # Perform Linear Regression
    # slope, intercept, r_value, p_value, std_err
    try:
        slope, intercept, r_value, p_value, std_err = stats.linregress(delta_t_values, power_values)
        r_squared = r_value**2
    except ValueError:
        # Fallback for constant data (variance is 0)
        # Assume intercept is 0 and calculate slope as mean(y) / mean(x)
        # This matches the simple average method
        avg_dt = delta_t_values.mean()
        avg_p = power_values.mean()
        
        if avg_dt == 0:
             raise ValueError("Average Delta T is zero. Cannot calculate U-factor.")
             
        slope = avg_p / avg_dt
        intercept = 0.0
        r_squared = float('nan') # Undefined for a single point
        r_value = float('nan')
    
    # Calculate U-factor from Slope
    # Slope (Watts / deg) = U (Watts/m2/K) * Area (m2)
    # U = Slope / Area
    
    # We need to be careful with units for the Slope.
    # Slope is (Power Unit) / (Temp Unit)
    # e.g. Watts / degC
    
    slope_quantity = slope * ureg(power_unit) / ureg(f"delta_{temp_unit}")
    
    u_factor = slope_quantity / area
    
    # R-value is inverse
    # Handle case where U-factor is 0 or negative (physically impossible but possible in regression of bad data)
    if u_factor.magnitude <= 0:
        r_value = float('inf') * ureg('meter**2 * kelvin / watt') # effectively infinite insulation or bad data
    else:
        r_value = 1 / u_factor
    
    return {
        'u_factor': u_factor,
        'u_factor_si': u_factor.to('watt / meter**2 / kelvin'),
        'u_factor_imperial': u_factor.to('BTU / hour / foot**2 / delta_degF'),
        'r_value': r_value,
        'r_value_si': r_value.to('meter**2 * kelvin / watt'),
        'r_value_imperial': r_value.to('hour * foot**2 * delta_degF / BTU'),
        'r_squared': r_squared,
        'intercept': intercept,
        'slope': slope
    }
