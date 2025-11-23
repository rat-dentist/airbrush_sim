# ui.py – user interface for CNC Airbrush Simulator (using PySide6)
# This script defines the main application window and its logic.

import sys
from typing import Optional, Tuple
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QPushButton,
    QLabel,
    QSlider,
    QLineEdit,
    QFileDialog,
    QMessageBox,
    QGroupBox,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QScrollArea,
)
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtCore import Qt, Slot

from PIL import Image, ImageQt
import numpy as np

# Import project modules
import config as cfg
import image_processing
import gcode

class CalibrationGuideDialog(QDialog):
    """A dialog window to explain the line calibration test."""
    def __init__(self, z_on: float, z_off: float, invert_z: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Calibration Guide")
        
        layout = QVBoxLayout(self)
        
        info_label = QLabel(
            "Calibration file generated. This test creates a series of horizontal lines, "
            "each at a different, constant <b>Z-axis height (needle position)</b>.\n\n"
            "<b>1. Find 'Z Off':</b> Find the first line where paint just begins to flow. The Z-height of the line *before* it is your ideal 'Z Off' value.\n"
            "<b>2. Find 'Z On':</b> Find the line that gives a rich, saturated color without bleeding. This is your ideal 'Z On' value.\n\n"
            "Use the list below to find the corresponding Z-height for each line."
        )
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        layout.addWidget(scroll_area)

        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_area.setWidget(scroll_content)

        # --- Generate the list of Z-heights for each line ---
        # If inverting, make the Z values negative. Otherwise, use them as is.
        z_on_processed = -z_on if invert_z else z_on
        z_off_processed = -z_off if invert_z else z_off
        
        # NOTE: This should match NUM_LINES in gcode.py
        NUM_LINES = 20 

        for i in range(NUM_LINES):
            fraction = i / (NUM_LINES - 1)
            # This logic MUST match generate_calibration_pattern
            z_pos = z_off_processed + (fraction * (z_on_processed - z_off_processed))
            line_label = QLabel(f"<b>Line {i + 1}:</b> {z_pos:.3f} mm")
            scroll_layout.addWidget(line_label)
        
        scroll_layout.addStretch()

        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        button_box.accepted.connect(self.accept)
        layout.addWidget(button_box)

        self.setMinimumWidth(400)


class AirbrushSimulator(QMainWindow):
    """Main application window."""

    def __init__(self):
        super().__init__()

        # --- Application State ---
        self.original_filepath: Optional[Path] = None
        self.grid_data: Optional[np.ndarray] = None
        self.aspect_ratio: float = 1.0
        self.last_active_dim = 'height' 

        # --- Window Setup ---
        self.setWindowTitle("CNC Airbrush G-code Generator")
        self.setGeometry(100, 100, 850, 750) 

        main_widget = QWidget()
        main_layout = QHBoxLayout(main_widget)
        self.setCentralWidget(main_widget)

        controls_layout = QVBoxLayout()
        main_layout.addLayout(controls_layout)

        # --- File Info Group ---
        file_group = QGroupBox("Image File")
        file_layout = QGridLayout(file_group)
        self.file_label = QLabel("None")
        self.load_button = QPushButton("Load Image")
        file_layout.addWidget(self.load_button, 0, 0)
        file_layout.addWidget(self.file_label, 0, 1, 1, 2)
        controls_layout.addWidget(file_group)

        # --- Parameters Group ---
        params_group = QGroupBox("Parameters")
        self.params_layout = QGridLayout(params_group)

        # Dimension Control
        self.link_aspect_checkbox = QCheckBox("Link Aspect Ratio")
        self.link_aspect_checkbox.setChecked(True)
        self.params_layout.addWidget(self.link_aspect_checkbox, 0, 0, 1, 3)

        # Create and add controls
        self._add_control('height', "Height (cm):", 1, cfg.DEFAULT_HEIGHT_CM, 1, cfg.MAX_HEIGHT_CM, 0.5)
        self._add_control('width', "Width (cm):", 2, cfg.DEFAULT_WIDTH_CM, 1, cfg.MAX_WIDTH_CM, 0.5)
        self._add_control('dot', "Dot Size (mm):", 3, cfg.DEFAULT_DOT_MM, 0.5, 10, 0.1)
        self._add_control('z_on', "Z On Pos (mm):", 4, cfg.DEFAULT_Z_ON_MM, 0, cfg.MAX_Z_MM_LIMIT, 0.1)
        self._add_control('z_off', "Z Off Pos (mm):", 5, cfg.DEFAULT_Z_OFF_MM, 0, cfg.MAX_Z_MM_LIMIT, 0.1)
        self._add_control('gamma', "Gamma:", 6, cfg.DEFAULT_GAMMA, 0.1, 3.0, 0.05)
        self._add_control('z_curve', "Needle Curve:", 7, cfg.DEFAULT_Z_CURVE, 0.1, 5.0, 0.05)
        self._add_control('paint_feed', "Paint Feed Rate:", 8, cfg.DEFAULT_PAINT_FEED_RATE, 100, cfg.PAINT_FEED_RATE_LIMIT, 50, is_int=True)
        self._add_control('offset', "Line Offset (mm):", 9, cfg.DEFAULT_LINE_OFFSET_MM, 0.0, 20.0, 0.1)
        
        # Add the Z-axis inversion checkbox
        self.invert_z_checkbox = QCheckBox("Invert Z-Axis Direction")
        self.invert_z_checkbox.setChecked(cfg.DEFAULT_INVERT_Z)
        self.params_layout.addWidget(self.invert_z_checkbox, 10, 0, 1, 3) # Span across 3 columns

        controls_layout.addWidget(params_group)

        # --- Output Info Group ---
        output_group = QGroupBox("Calculated Output Dimensions")
        output_layout = QGridLayout(output_group)
        self.actual_width_label = QLabel("Width: -- mm")
        self.actual_height_label = QLabel("Height: -- mm")
        output_layout.addWidget(self.actual_width_label, 0, 0)
        output_layout.addWidget(self.actual_height_label, 1, 0)
        controls_layout.addWidget(output_group)

        # --- Action Buttons ---
        action_button_layout = QVBoxLayout()
        self.export_button = QPushButton("Export G-code")
        self.export_button.setEnabled(False)
        self.calibrate_button = QPushButton("Generate Calibration File")
        action_button_layout.addWidget(self.export_button)
        action_button_layout.addWidget(self.calibrate_button)
        controls_layout.addLayout(action_button_layout)
        
        controls_layout.addStretch()

        # --- Right Panel (Image Preview) ---
        preview_layout = QVBoxLayout()
        main_layout.addLayout(preview_layout)
        self.preview_label = QLabel("Load an image to see a preview")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(400, 400)
        self.preview_label.setStyleSheet("border: 1px solid grey; background-color: lightgrey;")
        preview_layout.addWidget(self.preview_label)

        # --- Connect Signals and Slots ---
        self.load_button.clicked.connect(self.load_image)
        self.export_button.clicked.connect(self.export_raster_gcode)
        self.calibrate_button.clicked.connect(self.export_calibration_gcode)
        self.link_aspect_checkbox.toggled.connect(self._handle_aspect_ratio_toggle)


    def _add_control(self, name: str, label_text: str, row: int, default_val, min_val, max_val, step, is_int=False):
        """Helper to create a label, slider, and line edit for a parameter."""
        label = QLabel(label_text)
        slider = QSlider(Qt.Orientation.Horizontal)
        line_edit = QLineEdit(str(default_val))
        
        setattr(self, f"{name}_slider", slider)
        setattr(self, f"{name}_input", line_edit)

        factor = 1
        if not is_int:
            factor = 100 if name in ['gamma', 'z_curve'] else 10

        slider.setRange(int(min_val * factor), int(max_val * factor))
        slider.setValue(int(default_val * factor))
        slider.setSingleStep(int(step * factor))
        line_edit.setFixedWidth(60)

        slider.valueChanged.connect(lambda val, n=name: self._sync_controls(n, 'slider'))
        line_edit.editingFinished.connect(lambda n=name: self._sync_controls(n, 'input'))

        self.params_layout.addWidget(label, row, 0)
        self.params_layout.addWidget(slider, row, 1)
        self.params_layout.addWidget(line_edit, row, 2)

    def _sync_controls(self, source_name: str, source_widget: str):
        """Syncs a slider and a line edit and triggers updates."""
        slider = getattr(self, f"{source_name}_slider")
        line_edit = getattr(self, f"{source_name}_input")
        
        is_int = source_name in ['paint_feed']
        factor = 1
        if not is_int:
            factor = 100 if source_name in ['gamma', 'z_curve'] else 10
        
        try:
            if source_widget == 'slider':
                value = slider.value() / factor
                if is_int:
                    line_edit.setText(str(int(value)))
                elif source_name in ['gamma', 'z_curve']:
                    line_edit.setText(f"{value:.2f}")
                else:
                    line_edit.setText(f"{value:.1f}")
            else: # source_widget == 'input'
                value = float(line_edit.text())
                min_val = slider.minimum() / factor
                max_val = slider.maximum() / factor
                value = max(min_val, min(max_val, value)) # Clamp value
                
                slider.blockSignals(True)
                slider.setValue(int(value * factor))
                slider.blockSignals(False)
                
                if is_int:
                    line_edit.setText(str(int(value)))
                elif source_name in ['gamma', 'z_curve']:
                    line_edit.setText(f"{value:.2f}")
                else:
                    line_edit.setText(f"{value:.1f}")

        except ValueError:
            current_value_from_slider = slider.value() / factor
            if is_int:
                line_edit.setText(str(int(current_value_from_slider)))
            elif source_name in ['gamma', 'z_curve']:
                line_edit.setText(f"{current_value_from_slider:.2f}")
            else:
                line_edit.setText(f"{current_value_from_slider:.1f}")
            return 

        if self.link_aspect_checkbox.isChecked() and source_name in ['width', 'height']:
            if source_name == 'height':
                target_input = self.width_input
                target_slider = self.width_slider
                calculated_value = value * self.aspect_ratio
            else: # source_name == 'width'
                target_input = self.height_input
                target_slider = self.height_slider
                calculated_value = value / self.aspect_ratio
            
            target_factor = 10 
            target_min = target_slider.minimum() / target_factor
            target_max = target_slider.maximum() / target_factor
            calculated_value = max(target_min, min(target_max, calculated_value))

            target_input.blockSignals(True)
            target_slider.blockSignals(True)
            
            target_input.setText(f"{calculated_value:.1f}")
            target_slider.setValue(int(calculated_value * target_factor))
            
            target_input.blockSignals(False)
            target_slider.blockSignals(False)
        
        self.process_and_update_preview()

    @Slot()
    def _handle_aspect_ratio_toggle(self, checked):
        """Called when the link aspect ratio checkbox is toggled."""
        if checked and self.original_filepath:
            self.width_input.blockSignals(True)
            self.height_input.blockSignals(True)
            self.width_slider.blockSignals(True)
            self.height_slider.blockSignals(True)

            if self.last_active_dim == 'height':
                current_height = float(self.height_input.text())
                new_width = current_height * self.aspect_ratio
                self.width_input.setText(f"{new_width:.1f}")
                self.width_slider.setValue(int(new_width * 10))
            else: # last_active_dim == 'width'
                current_width = float(self.width_input.text())
                new_height = current_width / self.aspect_ratio
                self.height_input.setText(f"{new_height:.1f}")
                self.height_slider.setValue(int(new_height * 10))
            
            self.width_input.blockSignals(False)
            self.height_input.blockSignals(False)
            self.width_slider.blockSignals(False)
            self.height_slider.blockSignals(False)

        self.process_and_update_preview()

    @Slot()
    def load_image(self):
        filepath_str, _ = QFileDialog.getOpenFileName(self, "Select Image File", "", "Image Files (*.png *.jpg *.jpeg *.bmp)")
        if filepath_str:
            self.original_filepath = Path(filepath_str)
            with Image.open(self.original_filepath) as img:
                self.aspect_ratio = img.width / img.height
            self.file_label.setText(self.original_filepath.name)

            max_side = cfg.DEFAULT_MAX_SIDE_CM
            if self.aspect_ratio > 1: # Landscape
                new_width = max_side
                new_height = new_width / self.aspect_ratio
                self.last_active_dim = 'width'
            else: # Portrait or square
                new_height = max_side
                new_width = new_height * self.aspect_ratio
                self.last_active_dim = 'height'
            
            self.width_input.blockSignals(True)
            self.height_input.blockSignals(True)
            self.width_slider.blockSignals(True)
            self.height_slider.blockSignals(True)
            
            self.width_input.setText(f"{new_width:.1f}")
            self.height_input.setText(f"{new_height:.1f}")
            self.width_slider.setValue(int(new_width * 10))
            self.height_slider.setValue(int(new_height * 10))
            
            self.width_input.blockSignals(False)
            self.height_input.blockSignals(False)
            self.width_slider.blockSignals(False)
            self.height_slider.blockSignals(False)

            if self.last_active_dim == 'width':
                self._sync_controls('width', 'input') 
            else:
                self._sync_controls('height', 'input')

            self.export_button.setEnabled(True)
            
    def process_and_update_preview(self):
        if not self.original_filepath:
            self.preview_label.setText("Load an image to see a preview")
            self.actual_width_label.setText("Width: -- mm")
            self.actual_height_label.setText("Height: -- mm")
            return
        
        try:
            target_w_cm = float(self.width_input.text())
            target_h_cm = float(self.height_input.text())
            dot_size = float(self.dot_input.text())
            gamma = float(self.gamma_input.text())

            final_image_pil, self.grid_data, final_w, final_h = image_processing.load_and_sample(
                path=self.original_filepath, 
                dot_mm=dot_size, 
                target_width_cm=target_w_cm, 
                target_height_cm=target_h_cm,
                gamma=gamma
            )
            self.actual_width_label.setText(f"Width: {final_w:.2f} mm")
            self.actual_height_label.setText(f"Height: {final_h:.2f} mm")
            
            q_image = ImageQt.ImageQt(final_image_pil)
            pixmap = QPixmap.fromImage(q_image)
            self.preview_label.setPixmap(pixmap.scaled(self.preview_label.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.preview_label.setText("")

        except Exception as e:
            if self.original_filepath:
                QMessageBox.critical(self, "Error", f"Could not process image:\n{e}")
            self.preview_label.setText("Error loading or processing image.")
            self.actual_width_label.setText("Width: -- mm")
            self.actual_height_label.setText("Height: -- mm")


    @Slot()
    def export_raster_gcode(self):
        if self.grid_data is None or self.original_filepath is None:
            QMessageBox.warning(self, "Warning", "Please load and process an image first.")
            return

        out_filename = self.original_filepath.stem + "_raster.gcode"
        out_path = cfg.OUTPUT_DIR / out_filename

        try:
            gcode.generate(
                array=self.grid_data,
                dot_mm=float(self.dot_input.text()),
                out_file=out_path,
                z_on=float(self.z_on_input.text()),
                z_off=float(self.z_off_input.text()),
                paint_feed_rate=int(self.paint_feed_input.text()),
                line_offset_mm=float(self.offset_input.text()),
                z_curve=float(self.z_curve_input.text()),
                invert_z=self.invert_z_checkbox.isChecked()
            )
            QMessageBox.information(self, "Success", f"Raster G-code exported to:\n{out_path.resolve()}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not generate G-code:\n{e}")

    @Slot()
    def export_calibration_gcode(self):
        out_path = cfg.OUTPUT_DIR / "calibration.gcode"
        try:
            z_on = float(self.z_on_input.text())
            z_off = float(self.z_off_input.text())
            feed_rate = int(self.paint_feed_input.text())
            invert_z = self.invert_z_checkbox.isChecked()

            gcode.generate_calibration_pattern(
                out_file=out_path,
                z_on=z_on,
                z_off=z_off,
                paint_feed_rate=feed_rate,
                invert_z=invert_z
            )
            dialog = CalibrationGuideDialog(z_on, z_off, invert_z, self)
            dialog.exec()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not generate calibration file:\n{e}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.original_filepath:
            self.process_and_update_preview()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AirbrushSimulator()
    window.show()
    sys.exit(app.exec())

