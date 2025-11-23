# gcode.py
"""Convert a greyscale dot array into G-code commands."""

from pathlib import Path
from typing import Dict, List
import numpy as np
import config as cfg

def intensity_to_z_pos(intensity: int, z_on: float, z_off: float, z_curve: float = 1.0) -> float:
    """
    Maps a grayscale intensity (0-255) to a Z-axis position (needle retraction),
    applying a curve to account for non-linear paint flow.
    - 0 (black) maps to z_on (needle fully retracted).
    - 255 (white) maps to z_off (needle closed).
    - z_curve > 1.0 makes light tones lighter by keeping the needle more closed.
    - z_curve < 1.0 makes light tones darker by opening the needle sooner.
    """
    if z_on == z_off:
        return z_off
    
    inverted_value = 255 - intensity
    fraction = inverted_value / 255.0
    
    # Apply the response curve to the fraction
    curved_fraction = fraction ** z_curve
    
    z_range = z_on - z_off
    
    return z_off + (curved_fraction * z_range)

def generate(
    array: np.ndarray,
    dot_mm: float,
    out_file: Path,
    z_on: float,
    z_off: float,
    paint_feed_rate: int,
    line_offset_mm: float,
    z_curve: float,
    invert_z: bool = False
):
    """
    Generates G-code using a constant-air, constant-speed, needle-feathering technique.
    This version optimizes G-code by only outputting Z commands when the height changes.
    """
    # If inverting, make the Z values negative. Otherwise, use them as is.
    z_on_processed = -z_on if invert_z else z_on
    z_off_processed = -z_off if invert_z else z_off
    
    rows, cols = array.shape
    gcode = []

    # --- Build the header ---
    gcode.extend(cfg.BASE_HEADER)
    gcode.append(f"; --- Initializing ---")
    gcode.append(f"G0 Z{z_off_processed:.3f}") # Ensure needle is closed
    gcode.append(cfg.AIR_ON_CMD) 
    gcode.append(f"G4 P{cfg.PRESSURIZE_DWELL_S}") 

    # --- Generate commands for each raster line ---
    canvas_height_mm = (rows - 1) * dot_mm

    for r in range(rows):
        direction = 1 if r % 2 == 0 else -1
        x_coords_indices = list(range(cols)) if direction == 1 else list(range(cols - 1, -1, -1))
        
        first_pixel_idx = x_coords_indices[0]
        first_pixel_x = first_pixel_idx * dot_mm
        
        last_pixel_idx = x_coords_indices[-1]
        last_pixel_x = last_pixel_idx * dot_mm

        ramp_start_x = first_pixel_x - (direction * line_offset_mm)
        ramp_end_x = last_pixel_x + (direction * line_offset_mm)

        y_pos = round(canvas_height_mm - (r * dot_mm), 3)

        # --- Travel to Ramp Start (Air is ON, Needle is CLOSED) ---
        gcode.append(f"; --- Line {r+1} ---")
        gcode.append(f"G0 X{ramp_start_x:.3f} Y{y_pos}")

        # --- Ramp In (Feather needle open while moving) ---
        first_pixel_intensity = int(array[r, first_pixel_idx])
        first_pixel_z = intensity_to_z_pos(first_pixel_intensity, z_on_processed, z_off_processed, z_curve)
        # This move sets the feed rate for the entire line
        gcode.append(f"G1 X{first_pixel_x:.3f} Z{first_pixel_z:.3f} F{paint_feed_rate}")

        # --- Paint the core of the line (Optimized) ---
        last_commanded_z = first_pixel_z

        # Iterate through the rest of the pixels on the line
        for c_idx in x_coords_indices[1:]:
            intensity = int(array[r, c_idx])
            current_z = intensity_to_z_pos(intensity, z_on_processed, z_off_processed, z_curve)

            # If Z has changed, or if it's the very last pixel, output a command.
            if abs(current_z - last_commanded_z) > 0.001 or c_idx == last_pixel_idx:
                x_pos = round(c_idx * dot_mm, 3)
                gcode.append(f"G1 X{x_pos} Z{current_z:.3f}")
                last_commanded_z = current_z

        # --- Ramp Out (Feather needle closed while moving) ---
        gcode.append(f"G1 X{ramp_end_x:.3f} Z{z_off_processed:.3f}")

    # --- Build the footer ---
    gcode.append(f"; --- Job End ---")
    gcode.append(f"G1 Z{z_off_processed:.3f} F{cfg.FEED_RATE_Z_MM_MIN}") # Ensure needle is closed
    gcode.append(cfg.AIR_OFF_CMD)
    gcode.extend(cfg.BASE_FOOTER)
    gcode.append(cfg.AIR_OFF_CMD) # Final, redundant air off for safety

    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(gcode))


def generate_calibration_pattern(out_file: Path, z_on: float, z_off: float, paint_feed_rate: int, invert_z: bool = False):
    """
    Generates a Z-axis calibration G-code file by drawing a series of lines.
    Each line is drawn at a constant Z-height to test paint flow at that needle position.
    """
    # If inverting, make the Z values negative. Otherwise, use them as is.
    z_on_processed = -z_on if invert_z else z_on
    z_off_processed = -z_off if invert_z else z_off

    gcode = []
    gcode.extend(cfg.BASE_HEADER)
    gcode.append(cfg.AIR_ON_CMD)
    gcode.append(f"G4 P{cfg.PRESSURIZE_DWELL_S}")

    # --- Calibration Pattern Constants ---
    NUM_LINES = 20
    LINE_SPACING_MM = 5
    LINE_LENGTH_MM = 50
    
    for i in range(NUM_LINES):
        fraction = i / (NUM_LINES - 1)
        # Calibration uses a linear mapping to test the physical range
        z_pos = z_off_processed + (fraction * (z_on_processed - z_off_processed))
        
        y_pos = round(i * LINE_SPACING_MM, 3)

        gcode.append(f"; --- Line {i + 1} at Z={z_pos:.3f} ---")
        # Move to start of the line with needle closed
        gcode.append(f"G0 X0 Y{y_pos} Z{z_off_processed:.3f}")
        
        # Set the needle to the test position.
        gcode.append(f"G1 Z{z_pos:.3f} F{cfg.FEED_RATE_Z_MM_MIN}")
        
        # Paint the line.
        gcode.append(f"G1 X{LINE_LENGTH_MM} F{paint_feed_rate}")
        
        # Retract needle to closed position at the end of the line
        gcode.append(f"G1 Z{z_off_processed:.3f} F{cfg.FEED_RATE_Z_MM_MIN}")

    # --- Build the footer ---
    gcode.append(cfg.AIR_OFF_CMD)
    gcode.extend(cfg.BASE_FOOTER)
    
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text("\n".join(gcode))

