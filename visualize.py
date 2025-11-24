#!/usr/bin/env python3
"""
Visualization script for Ecobee data.

Plots indoor/outdoor temperatures and heating periods to help users
select appropriate date ranges for U-factor analysis.
"""
import click
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from u_factor.io import load_data, parse_ecobee_csv


@click.command(context_settings=dict(help_option_names=['-h', '--help']))
@click.argument('input_file', type=click.Path(exists=True))
@click.option('--furnace-btu', '-b', type=float, help='Furnace capacity in BTU/hr (for power calculation).')
@click.option('--output', '-o', type=click.Path(), help='Save plot to file instead of displaying.')
def main(input_file, furnace_btu, output):
    """
    Visualize Ecobee data: temperatures and heating periods.
    
    INPUT_FILE: Path to the Ecobee CSV export file.
    
    This creates an interactive plot showing:
    - Indoor temperature
    - Outdoor temperature
    - Heating periods (shaded regions)
    
    Use the plot's zoom and pan tools to identify good date ranges
    for U-factor analysis.
    """
    click.echo(f"Loading data from {input_file}...")
    
    try:
        # Load data with relaxed requirements (we just need temps and timestamp)
        df = load_data(input_file, required_columns=['timestamp', 'indoor_temp', 'outdoor_temp'])
    except Exception as e:
        click.echo(f"Error loading data: {e}", err=True)
        return 1
    
    # Check for Ecobee runtime columns
    ecobee_cols = [c for c in df.columns if 'heat stage 1 (sec)' in c or 'auxheat1' in c]
    
    if ecobee_cols:
        if furnace_btu:
            click.echo("Parsing Ecobee heating data...")
            furnace_watts = furnace_btu * 0.29307107
            df = parse_ecobee_csv(df, furnace_capacity_watts=furnace_watts)
        else:
            # Create a binary heating indicator from runtime
            click.echo("Creating heating indicator from runtime data...")
            # Sum all heating runtime columns
            heating_runtime = df[[c for c in df.columns if 'heat stage 1 (sec)' in c or 'auxheat1' in c]].sum(axis=1)
            df['heating_on'] = (heating_runtime > 0).astype(int)
    
    # Create the plot
    click.echo("Creating visualization...")
    fig, ax1 = plt.subplots(figsize=(14, 6))
    
    # Plot temperatures on primary axis
    ax1.plot(df['timestamp'], df['indoor_temp'], label='Indoor Temp', color='red', linewidth=1.5)
    ax1.plot(df['timestamp'], df['outdoor_temp'], label='Outdoor Temp', color='blue', linewidth=1.5)
    ax1.set_xlabel('Date/Time', fontsize=12)
    ax1.set_ylabel('Temperature (°F)', fontsize=12)
    ax1.legend(loc='upper left')
    ax1.grid(True, alpha=0.3)
    
    # Format x-axis for dates
    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%m/%d'))
    ax1.xaxis.set_major_locator(mdates.DayLocator(interval=2))
    plt.setp(ax1.xaxis.get_majorticklabels(), rotation=45, ha='right')
    
    # Add heating periods as shaded regions
    if 'heating_on' in df.columns:
        # Find continuous heating periods
        df['heating_change'] = df['heating_on'].diff()
        heating_starts = df[df['heating_change'] == 1]['timestamp']
        heating_ends = df[df['heating_change'] == -1]['timestamp']
        
        # Handle edge cases
        if df['heating_on'].iloc[0] == 1:
            heating_starts = pd.concat([pd.Series([df['timestamp'].iloc[0]]), heating_starts])
        if df['heating_on'].iloc[-1] == 1:
            heating_ends = pd.concat([heating_ends, pd.Series([df['timestamp'].iloc[-1]])])
        
        # Shade heating periods
        for start, end in zip(heating_starts, heating_ends):
            ax1.axvspan(start, end, alpha=0.2, color='orange', label='Heating' if start == heating_starts.iloc[0] else '')
    
    elif 'heating_power' in df.columns:
        # Plot heating power on secondary axis
        ax2 = ax1.twinx()
        ax2.fill_between(df['timestamp'], 0, df['heating_power'], 
                         alpha=0.3, color='orange', label='Heating Power')
        ax2.set_ylabel('Heating Power (W)', fontsize=12)
        ax2.legend(loc='upper right')
    
    # Title with date range
    date_range = f"{df['timestamp'].min().strftime('%Y-%m-%d')} to {df['timestamp'].max().strftime('%Y-%m-%d')}"
    plt.title(f'Temperature and Heating Data\n{date_range}', fontsize=14, fontweight='bold')
    
    plt.tight_layout()
    
    if output:
        click.echo(f"Saving plot to {output}...")
        plt.savefig(output, dpi=150, bbox_inches='tight')
        click.echo("Done!")
    else:
        click.echo("\nDisplaying interactive plot...")
        click.echo("Use the zoom and pan tools to explore the data.")
        click.echo("Close the plot window when done.")
        plt.show()
    
    return 0


if __name__ == '__main__':
    exit(main())
