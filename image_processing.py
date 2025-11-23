# image_processing.py
"""Load an image, rescale it, and convert to a greyscale dot grid."""

from pathlib import Path
from typing import Tuple
import numpy as np
from PIL import Image, ImageOps

import config as cfg

def apply_gamma_correction(img_array: np.ndarray, gamma: float) -> np.ndarray:
    """
    Applies gamma correction to a NumPy array of image data.
    Values are normalized, gamma is applied, and then scaled back to 0-255.
    """
    if gamma == 1.0:
        return img_array
        
    # Normalize the array to 0-1 range
    normalized_array = img_array / 255.0
    # Apply the gamma correction formula
    gamma_corrected = np.power(normalized_array, gamma)
    # Scale back to 0-255 and convert to 8-bit integer
    return (gamma_corrected * 255).astype(np.uint8)


def load_and_sample(
    path: Path,
    dot_mm: float,
    target_width_cm: float,
    target_height_cm: float,
    gamma: float
) -> Tuple[Image.Image, np.ndarray, float, float]:
    """
    Loads an image, resizes it, applies gamma correction, and samples it 
    into a grid of grayscale values.

    Args:
        path: The file path to the image.
        dot_mm: The diameter of a single dot in millimeters.
        target_width_cm: The desired width in cm.
        target_height_cm: The desired height in cm.
        gamma: The gamma correction factor.

    Returns:
        A tuple containing:
        - The final processed PIL Image object (for previews).
        - A NumPy array of gamma-corrected grayscale values (0-255).
        - The final calculated width in mm.
        - The final calculated height in mm.
    """
    img = Image.open(path)

    # --- Convert target dimensions to mm ---
    width_mm = target_width_cm * cfg.MM_PER_CM
    height_mm = target_height_cm * cfg.MM_PER_CM

    # --- Check against machine limits and scale down if necessary ---
    max_width_mm = cfg.MAX_WIDTH_CM * cfg.MM_PER_CM
    max_height_mm = cfg.MAX_HEIGHT_CM * cfg.MM_PER_CM

    if width_mm > max_width_mm or height_mm > max_height_mm:
        width_ratio = width_mm / max_width_mm if width_mm > max_width_mm else 1.0
        height_ratio = height_mm / max_height_mm if height_mm > max_height_mm else 1.0
        
        scale_down_factor = max(width_ratio, height_ratio)
        width_mm /= scale_down_factor
        height_mm /= scale_down_factor

    # --- Calculate dot grid dimensions ---
    dots_horiz = int(round(width_mm / dot_mm))
    dots_vert = int(round(height_mm / dot_mm))

    # Ensure at least one dot in each dimension
    if dots_horiz < 1: dots_horiz = 1
    if dots_vert < 1: dots_vert = 1

    # Resize the image to the calculated dot grid dimensions
    img_resized = img.resize((dots_horiz, dots_vert), Image.Resampling.LANCZOS)

    # Convert to grayscale and then to a NumPy array
    img_gray = ImageOps.grayscale(img_resized)
    array_gray = np.array(img_gray, dtype=np.uint8)

    # --- Apply Gamma Correction ---
    gamma_corrected_array = apply_gamma_correction(array_gray, gamma)
    
    # Create a new PIL image from the corrected array for the preview
    final_image = Image.fromarray(gamma_corrected_array, mode='L')

    return final_image, gamma_corrected_array, width_mm, height_mm

