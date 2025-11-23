# config.py
"""Centralised machine & UI defaults."""

from pathlib import Path

# --- Machine Physical Limits ---
MAX_WIDTH_CM = 130.0
MAX_HEIGHT_CM = 130.0

# --- User Interface Defaults ---
DEFAULT_MAX_SIDE_CM = 20.0    # The default size for the longest side of a loaded image
DEFAULT_WIDTH_CM = 20.0       # Default UI width when no image is loaded
DEFAULT_HEIGHT_CM = 20.0      # Default UI height when no image is loaded
DEFAULT_DOT_MM = 1          # Default airbrush dot diameter
DEFAULT_Z_ON_MM = 1       # Default Z height for maximum paint flow (needle open)
DEFAULT_Z_OFF_MM = 0      # Default Z height to stop paint flow (needle closed)
MAX_Z_MM_LIMIT = 10.0         # Upper limit for the Z-axis slider

# --- Parameters for dynamic speed and density ---
DEFAULT_PAINT_FEED_RATE = 12000 # The single, constant feed rate for all painting moves
PAINT_FEED_RATE_LIMIT = 30000 # The maximum value for the feed rate slider
DEFAULT_GAMMA = 1.0           # Default gamma correction value (1.0 is neutral)
DEFAULT_Z_CURVE = 1         # Default needle response curve. >1.0 means less paint in lighter areas.
DEFAULT_LINE_OFFSET_MM = 1.1  # Default offset to compensate for line start/end lag
DEFAULT_INVERT_Z = False      # Default for Z-axis inversion

# --- Physical Machine Parameters ---
# Motion & timing
FEED_RATE_Z_MM_MIN = 300      # Feed rate for Z movements (typically slower)
AIR_ON_CMD = "M3 S750"        # G-code to turn air supply on
AIR_OFF_CMD = "M3 S250"       # G-code to turn air supply off
PRESSURIZE_DWELL_S = 0.5      # Dwell time in seconds to wait after turning air on

# --- G-code Structure ---
BASE_HEADER = [
    "G90",             # Use absolute positioning
    "G21",             # Set units to millimeters
    "G92 X0 Y0 Z0",    # Set the current position as the origin for all axes
]
BASE_FOOTER = [
    f"G1 X0 Y0 F{PAINT_FEED_RATE_LIMIT}", # Return home at max possible speed
]

# --- File and Directory Settings ---
OUTPUT_DIR = Path("output") # Folder where G-code files will be saved

# --- Constants ---
MM_PER_CM = 10.0 # Conversion factor for millimeters to centimeters

