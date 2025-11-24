import click
import pandas as pd
import sys
from u_factor.io import load_data
from u_factor.calculator import calculate_u_factor
from u_factor.event_parser import parse_state_history
from u_factor.benchmark import get_benchmark_comparison

@click.command(context_settings=dict(help_option_names=['-h', '--help']))
@click.argument('input_file', type=click.Path(exists=True))
@click.option('--area-sq-ft', '-af', type=float, help='Surface area in square feet.')
@click.option('--area-sq-m', '-am', type=float, help='Surface area in square meters.')
@click.option('--furnace-btu', '-b', type=float, help='Furnace capacity in BTU/hr. Required if input is an event log.')
@click.option('--propane-gallons', type=float, help='Propane consumed over the analysis period (gallons). Alternative to --furnace-btu for more accurate measurements.')
@click.option('--resampling-frequency', '-f', default='1h', help='Resampling frequency for event logs (default: 1h).')
@click.option('--benchmark', '-B', is_flag=True, help='Run benchmark comparison against typical homes.')
@click.option('--state', '-s', default='VT', help='State code for benchmark comparison (default: VT).')
@click.option('--format', '-F', type=click.Choice(['csv', 'json']), help='Input file format (optional, auto-detected).')
@click.option('--begin', type=click.DateTime(), help='Start datetime for analysis (YYYY-MM-DD HH:MM).')
@click.option('--end', type=click.DateTime(), help='End datetime for analysis (YYYY-MM-DD HH:MM).')
@click.option('--duct-efficiency', type=float, default=100.0, help='Duct system efficiency percentage (default: 100). Use 70-85 for ducts in unconditioned spaces.')
@click.option('--plot', '-p', is_flag=True, help='Display regression plot showing data points and fitted line.')
@click.option('--plot-output', type=click.Path(), help='Save regression plot to file instead of displaying.')
def main(input_file, area_sq_ft, area_sq_m, furnace_btu, propane_gallons, resampling_frequency, benchmark, state, format, begin, end, duct_efficiency, plot, plot_output):
    """
    U-Factor Calculator CLI.

    Calculates the U-factor of a building based on heating power and temperature data.
    
    INPUT_FILE: Path to the input data file (CSV or JSON).
    """
    click.echo(f"Loading data from {input_file}...")
    
    if area_sq_ft is not None and area_sq_m is not None:
        click.echo("Error: Please provide either --area-sq-ft or --area-sq-m, not both.", err=True)
        sys.exit(1)
    
    if area_sq_ft is None and area_sq_m is None:
        click.echo("Error: Please provide either --area-sq-ft or --area-sq-m.", err=True)
        sys.exit(1)
        
    if area_sq_ft is not None:
        area = area_sq_ft
        area_unit = 'ft**2'
    else:
        area = area_sq_m
        area_unit = 'meter**2'
    
    # Handle propane gallons if provided
    if propane_gallons is not None:
        if furnace_btu is not None:
            click.echo("Error: Please provide either --furnace-btu or --propane-gallons, not both.", err=True)
            sys.exit(1)
        
        if not begin or not end:
            click.echo("Error: --propane-gallons requires both --begin and --end to calculate time period.", err=True)
            sys.exit(1)
        
        # Calculate BTU/hr from propane consumption
        # 1 gallon propane = 91,500 BTU (approximately)
        total_btu = propane_gallons * 91500
        
        # Calculate hours in the period
        time_delta = end - begin
        hours = time_delta.total_seconds() / 3600
        
        if hours <= 0:
            click.echo("Error: End time must be after begin time.", err=True)
            sys.exit(1)
        
        furnace_btu = total_btu / hours
        click.echo(f"Propane consumption: {propane_gallons:.1f} gallons over {hours/24:.1f} days")
        click.echo(f"Calculated average BTU/hr: {furnace_btu:,.0f} BTU/hr")
        click.echo("Note: This includes all propane appliances (furnace, water heater, dryer, stove)")
    
    # Validate and apply duct efficiency
    if duct_efficiency <= 0 or duct_efficiency > 100:
        click.echo("Error: Duct efficiency must be between 0 and 100.", err=True)
        sys.exit(1)
    
    if duct_efficiency < 100 and furnace_btu:
        effective_btu = furnace_btu * (duct_efficiency / 100.0)
        click.echo(f"Applying duct efficiency: {duct_efficiency}% of {furnace_btu:,.0f} BTU/hr = {effective_btu:,.0f} BTU/hr")
        furnace_btu = effective_btu
    
    try:
        # We relax the requirement for heating_power initially to support event logs
        df = load_data(input_file, format=format, required_columns=['timestamp', 'indoor_temp', 'outdoor_temp'])
    except Exception as e:
        click.echo(f"Error loading data: {e}", err=True)
        sys.exit(1)

    # Check if we need to parse events or Ecobee data
    # Heuristic: check for 'hvac_state' or Ecobee runtime columns if 'heating_power' is missing
    if 'heating_power' not in df.columns:
        # Check for Ecobee runtime columns
        ecobee_cols = [c for c in df.columns if 'heat stage 1 (sec)' in c or 'auxheat1' in c]
        
        if ecobee_cols:
            if not furnace_btu:
                click.echo("Error: Input appears to be an Ecobee export (found runtime columns), but --furnace-btu is missing.", err=True)
                sys.exit(1)
            
            click.echo("Parsing Ecobee data to heating power...")
            from u_factor.io import parse_ecobee_csv
            
            # Convert BTU/hr to Watts
            furnace_watts = furnace_btu * 0.29307107
            
            df = parse_ecobee_csv(df, furnace_capacity_watts=furnace_watts)
            
            # Resample to desired frequency
            # We assume temperature and power need to be averaged
            click.echo(f"Resampling data to {resampling_frequency}...")
            cols_to_resample = ['indoor_temp', 'outdoor_temp', 'heating_power']
            df = df.set_index('timestamp')[cols_to_resample].resample(resampling_frequency).mean().reset_index()
            
        elif 'hvac_state' in df.columns:
            if not furnace_btu:
                click.echo("Error: Input appears to be an event log (found 'hvac_state'), but --furnace-btu is missing.", err=True)
                sys.exit(1)
            
            click.echo("Parsing event log to heating power...")
            
            # Preserve and resample temperature data
            # We assume temperature data needs to be averaged over the same frequency
            temp_cols = ['indoor_temp', 'outdoor_temp']
            # Ensure timestamp is datetime for resampling
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            
            # Resample temps
            temp_resampled = df.set_index('timestamp')[temp_cols].resample(resampling_frequency).mean().reset_index()
            
            # Parse power
            power_df = parse_state_history(df, furnace_btu_hr=furnace_btu, freq=resampling_frequency)
            
            # Merge
            df = pd.merge(power_df, temp_resampled, on='timestamp', how='inner')
        else:
            click.echo("Error: Input file must contain 'heating_power' column, 'hvac_state', or Ecobee runtime columns.", err=True)
            click.echo(f"Columns found: {df.columns.tolist()}", err=True)
            sys.exit(1)

    # Filter by date range if provided
    if begin or end:
        click.echo("Filtering data by date range...")
        if begin:
            df = df[df['timestamp'] >= begin]
        if end:
            df = df[df['timestamp'] <= end]
        
        if df.empty:
            click.echo("Error: No data found in the specified date range.", err=True)
            sys.exit(1)
        click.echo(f"Data points after filtering: {len(df)}")

    # Calculate U-Factor
    click.echo("Calculating U-Factor...")
    try:
        results = calculate_u_factor(df, surface_area=area, surface_area_unit=area_unit)
    except Exception as e:
        click.echo(f"Error calculating U-Factor: {e}", err=True)
        sys.exit(1)

    click.echo("\n--- Results ---")
    click.echo(f"Calculated U-Factor (SI): {results['u_factor_si']:.4f}")
    click.echo(f"Calculated R-Value (Imperial): {results['r_value_imperial']:.2f}")
    click.echo(f"R-Squared: {results['r_squared']:.4f}")
    click.echo(f"Intercept: {results['intercept']:.2f} Watts")

    if benchmark:
        click.echo("\n--- Benchmark ---")
        try:
            u_val = results['u_factor_si'].magnitude
            bench = get_benchmark_comparison(u_val, state=state)
            
            click.echo(f"Location: State {state} -> Climate Zone {bench['climate_zone']}")
            click.echo(f"Your U-Factor: {u_val:.2f}")
            click.echo(f"Typical Median: {bench['typical_median']:.2f}")
            click.echo(f"Percentile: {bench['percentile']:.1f}% ({bench['interpretation']})")
        except Exception as e:
            click.echo(f"Error running benchmark: {e}", err=True)

    if plot or plot_output:
        click.echo("\n--- Regression Plot ---")
        try:
            import matplotlib.pyplot as plt
            import numpy as np
            
            # Calculate temperature difference
            delta_t = df['indoor_temp'] - df['outdoor_temp']
            
            # Get the regression line parameters
            # Power = slope * delta_t + intercept
            # where slope = U * Area
            u_value = results['u_factor_si'].magnitude
            slope = results['slope'] if isinstance(results['slope'], (int, float)) else results['slope'].magnitude
            intercept = results['intercept'] if isinstance(results['intercept'], (int, float)) else results['intercept'].magnitude
            r_value_imperial = results['r_value_imperial'].magnitude
            
            # Create the plot
            fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
            
            # Left plot: Scatter with regression line
            ax1.scatter(delta_t, df['heating_power'], alpha=0.5, s=20, label='Measured Data')
            
            # Plot regression line
            delta_t_range = np.linspace(delta_t.min(), delta_t.max(), 100)
            predicted_power = slope * delta_t_range + intercept
            ax1.plot(delta_t_range, predicted_power, 'r-', linewidth=2, 
                    label=f'Regression Line\n(R² = {results["r_squared"]:.3f})')
            
            # Add zero line
            ax1.axhline(y=0, color='k', linestyle='--', alpha=0.3, linewidth=1)
            ax1.axvline(x=0, color='k', linestyle='--', alpha=0.3, linewidth=1)
            
            ax1.set_xlabel('Temperature Difference (Indoor - Outdoor) [°F]', fontsize=11)
            ax1.set_ylabel('Heating Power [W]', fontsize=11)
            ax1.set_title('U-Factor Regression Analysis', fontsize=12, fontweight='bold')
            ax1.legend(loc='upper left')
            ax1.grid(True, alpha=0.3)
            
            # Add equation text
            eq_text = f'Power = {slope:.1f} × ΔT + {intercept:.1f}\n'
            eq_text += f'U-Factor = {u_value:.3f} W/m²K\n'
            eq_text += f'R-Value = {r_value_imperial:.2f}'
            ax1.text(0.98, 0.02, eq_text, transform=ax1.transAxes,
                    fontsize=9, verticalalignment='bottom', horizontalalignment='right',
                    bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
            
            # Right plot: Residuals
            predicted = slope * delta_t + intercept
            residuals = df['heating_power'] - predicted
            
            ax2.scatter(delta_t, residuals, alpha=0.5, s=20, color='green')
            ax2.axhline(y=0, color='r', linestyle='-', linewidth=2, label='Perfect Fit')
            ax2.set_xlabel('Temperature Difference (Indoor - Outdoor) [°F]', fontsize=11)
            ax2.set_ylabel('Residuals [W]', fontsize=11)
            ax2.set_title('Residual Plot', fontsize=12, fontweight='bold')
            ax2.legend()
            ax2.grid(True, alpha=0.3)
            
            # Add residual statistics
            residual_std = residuals.std()
            residual_text = f'Std Dev: {residual_std:.1f} W\n'
            residual_text += f'Mean: {residuals.mean():.1f} W'
            ax2.text(0.98, 0.98, residual_text, transform=ax2.transAxes,
                    fontsize=9, verticalalignment='top', horizontalalignment='right',
                    bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.5))
            
            plt.tight_layout()
            
            if plot_output:
                click.echo(f"Saving regression plot to {plot_output}...")
                plt.savefig(plot_output, dpi=150, bbox_inches='tight')
                click.echo("Plot saved!")
            else:
                click.echo("Displaying regression plot...")
                click.echo("Close the plot window to continue.")
                plt.show()
            
        except ImportError:
            click.echo("Error: matplotlib not installed. Install with: uv pip install matplotlib", err=True)
        except Exception as e:
            click.echo(f"Error creating plot: {e}", err=True)

if __name__ == '__main__':
    main()
