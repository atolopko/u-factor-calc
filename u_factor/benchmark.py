import numpy as np
from scipy import stats

# Simplified mapping of State to dominant IECC Climate Zone
# Source: DOE/IECC general maps. 
# Note: Many states have multiple zones. This maps to the most populous or representative zone.
STATE_TO_ZONE = {
    'AL': '3', 'AK': '8', 'AZ': '2', 'AR': '3', 'CA': '3', 'CO': '5',
    'CT': '5', 'DE': '4', 'FL': '2', 'GA': '3', 'HI': '1', 'ID': '5',
    'IL': '5', 'IN': '5', 'IA': '5', 'KS': '4', 'KY': '4', 'LA': '3',
    'ME': '6', 'MD': '4', 'MA': '5', 'MI': '5', 'MN': '6', 'MS': '3',
    'MO': '4', 'MT': '6', 'NE': '5', 'NV': '5', 'NH': '6', 'NJ': '4',
    'NM': '4', 'NY': '5', 'NC': '4', 'ND': '7', 'OH': '5', 'OK': '3',
    'OR': '4', 'PA': '5', 'RI': '5', 'SC': '3', 'SD': '6', 'TN': '4',
    'TX': '3', 'UT': '5', 'VT': '6', 'VA': '4', 'WA': '4', 'WV': '5',
    'WI': '6', 'WY': '6', 'DC': '4'
}

# Typical U-Factor Distributions for EXISTING Homes by Climate Zone
# Modeled as Log-Normal: { 'mean': log_mean, 'std': log_std }
#
# DATA SOURCES & ESTIMATION METHODOLOGY:
# 1. IECC Climate Zones: Mapped from State using DOE/PNNL maps.
#    - https://basc.pnnl.gov/images/iecc-climate-zone-map
# 2. U-Factor Values:
#    - "Median" values are estimated based on typical existing housing stock (pre-2010).
#    - Sources considered:
#      - RESNET 2019 Data: Average HERS scores and envelope leakage.
#        https://www.resnet.us/articles/trends-in-hers-rated-homes/
#      - NREL/OpenEI: Building Component Library (BCL) existing home references.
#        https://bcl.nrel.gov/
#      - IECC 2009/2012 Prescriptive Paths (used as a baseline for "average" stock).
#        https://codes.iccsafe.org/content/IECC2009/chapter-4-residential-energy-efficiency
#    - Logic:
#      - Zone 1 (Hot): Insulation is less critical/common. High U-factors (poor insulation).
#      - Zone 8 (Cold): Insulation is critical. Lower U-factors (better insulation).
#      - Sigma (Variance): Assumed 0.5 (log-scale) to account for wide variety in age/renovation.
#
# NOTE: These are statistical approximations for benchmarking purposes, not precise survey data.
BENCHMARKS = {
    '1': {'median': 1.2, 'sigma': 0.6},
    '2': {'median': 1.0, 'sigma': 0.5},
    '3': {'median': 0.8, 'sigma': 0.45},
    '4': {'median': 0.7, 'sigma': 0.4},
    '5': {'median': 0.5, 'sigma': 0.3},
    '6': {'median': 0.45, 'sigma': 0.25},
    '7': {'median': 0.4, 'sigma': 0.2},
    '8': {'median': 0.35, 'sigma': 0.2},
    'unknown': {'median': 0.7, 'sigma': 0.5} # Fallback
}

def get_benchmark_comparison(u_factor_si: float, state: str = None):
    """
    Compares a U-factor against typical homes in the location's climate zone.
    
    Args:
        u_factor_si: The calculated U-factor in W/m^2K.
        state: Two-letter US State abbreviation (e.g., 'NY', 'CA').
    """
    zone = 'unknown'
    if state:
        zone = STATE_TO_ZONE.get(state.upper(), 'unknown')
    
    params = BENCHMARKS.get(zone, BENCHMARKS['unknown'])
    median = params['median']
    s = params['sigma']
    
    # Log-Normal Parameters
    scale = median
    
    percentile = stats.lognorm.cdf(u_factor_si, s, scale=scale) * 100
    
    return {
        'climate_zone': zone,
        'percentile': percentile,
        'typical_median': median,
        'interpretation': _interpret_percentile(percentile)
    }

def _interpret_percentile(p):
    if p < 10:
        return "Excellent (Top 10%)"
    elif p < 30:
        return "Good (Better than average)"
    elif p < 70:
        return "Average (Typical Stock)"
    elif p < 90:
        return "Poor (Below average)"
    else:
        return "Very Poor (Bottom 10%)"
