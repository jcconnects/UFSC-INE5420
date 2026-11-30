"""Dialog to add a new object: name, type, coordinates, and paint colour.

The dialog only gathers raw input and hands it to the controller; it performs
no coordinate parsing itself (that lives in persistence.parser). Trabalho 1.2
adds the colour picker: the chosen RGB colours the object's lines/borders.
Trabalho 1.4 adds the "Filled" checkbox: the user decides at creation whether a
polygon is drawn as a wireframe or filled. It only affects wireframes; points
and lines have no interior to fill. Trabalho 1.7 makes the world 3D: every type
accepts `(x, y, z)` (a missing z is 0), and an object3d takes its points in
pairs, one segment per pair. Trabalho 1.9's surface takes the rows of its
geometry matrices split by `;`, 16 control points per patch. Trabalho 1.10's
B-Spline surface takes one control matrix of 4x4 up to 20x20 the same way.
"""

from __future__ import annotations

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QPushButton,
)

from domain.objects import Color, ObjectType

from .viewport_widget import DEFAULT_PAINT


class ObjectDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add object")

        self.name_field = QLineEdit()
        self.type_field = QComboBox()
        for object_type in ObjectType:
            if object_type is not ObjectType.MESH:  # meshes come from .obj faces
                self.type_field.addItem(object_type.value, object_type)
        self.coordinates_field = QLineEdit()

        self._color: Color = DEFAULT_PAINT
        self.color_button = QPushButton()
        self.color_button.clicked.connect(self._pick_color)
        self._refresh_color_button()

        # Filled applies to polygons only; disable it for point/line/curve so
        # the choice can never be misread as "a filled line".
        self.filled_field = QCheckBox("Filled polygon")
        self.type_field.currentIndexChanged.connect(self._sync_filled_enabled)
        self.type_field.currentIndexChanged.connect(self._sync_coordinate_hint)
        self._sync_filled_enabled()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QFormLayout(self)
        layout.addRow("Name", self.name_field)
        layout.addRow("Type", self.type_field)
        layout.addRow("Coordinates", self.coordinates_field)
        layout.addRow("Color", self.color_button)
        layout.addRow("Fill", self.filled_field)
        layout.addRow(buttons)

        self._sync_coordinate_hint()

    def _sync_coordinate_hint(self) -> None:
        # A curve needs a chained control-point count (4, 7, 10, ...); nudge the
        # user with the placeholder so the input format is obvious per type.
        object_type = self.type_field.currentData()
        if object_type is ObjectType.CURVE:
            self.coordinates_field.setPlaceholderText(
                "(x1,y1),(x2,y2),(x3,y3),(x4,y4),... — 4, 7, 10, ... points"
            )
        elif object_type is ObjectType.BSPLINE:
            # A uniform cubic B-Spline needs 4+ control points (any count); it has
            # N-3 segments over sliding windows of four.
            self.coordinates_field.setPlaceholderText(
                "(x1,y1),(x2,y2),(x3,y3),(x4,y4),... — 4 or more points"
            )
        elif object_type is ObjectType.OBJECT3D:
            # Trabalho 1.7: a wireframe model is a list of segments, typed as
            # consecutive point pairs.
            self.coordinates_field.setPlaceholderText(
                "(x1,y1,z1),(x2,y2,z2),... — pairs: one segment per pair"
            )
        elif object_type is ObjectType.SURFACE:
            # Trabalho 1.9: the geometry matrix row by row, read 16 points at a
            # time -- every 4 rows of 4 points make one patch.
            self.coordinates_field.setPlaceholderText(
                "(x11,y11,z11),...,(x14,y14,z14);(x21,...);... — 4 points per row, "
                "rows split by ';', every 4 rows (16 points) = one patch"
            )
        elif object_type is ObjectType.BSPLINE_SURFACE:
            # Trabalho 1.10: the whole control matrix; the SGI splits it into
            # its 4x4 sub-matrices, one patch each.
            self.coordinates_field.setPlaceholderText(
                "(x11,y11,z11),...;(x21,...);... — control matrix 4x4 to 20x20, "
                "rows split by ';'"
            )
        else:
            self.coordinates_field.setPlaceholderText("(x1, y1, z1),(x2, y2, z2),... — z optional")

    def _sync_filled_enabled(self) -> None:
        is_wireframe = self.type_field.currentData() is ObjectType.WIREFRAME
        self.filled_field.setEnabled(is_wireframe)
        if not is_wireframe:
            self.filled_field.setChecked(False)

    def _pick_color(self) -> None:
        initial = QColor(*self._color)
        chosen = QColorDialog.getColor(initial, self, "Pick paint color")
        if chosen.isValid():
            self._color = (chosen.red(), chosen.green(), chosen.blue())
            self._refresh_color_button()

    def _refresh_color_button(self) -> None:
        r, g, b = self._color
        self.color_button.setText(f"rgb({r}, {g}, {b})")
        # A readable swatch: fill with the colour, flip text to keep contrast.
        luminance = 0.299 * r + 0.587 * g + 0.114 * b
        text_color = "black" if luminance > 140 else "white"
        self.color_button.setStyleSheet(
            f"background-color: rgb({r}, {g}, {b}); color: {text_color};"
        )

    def values(self) -> tuple[str, ObjectType, str, Color, bool]:
        """(name, type, raw coordinates string, RGB color, filled) as entered."""
        return (
            self.name_field.text().strip(),
            self.type_field.currentData(),
            self.coordinates_field.text().strip(),
            self._color,
            self.filled_field.isChecked(),
        )
