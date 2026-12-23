"""Filament Container Label Holder — Curved-Back Cereal Drybox Variant.

Same flat slide-in dovetail label slot (`58.0 x 18.0 mm`, `0.256 mm` flank
clearance, `0.8 mm` top lead-in chamfer) as `models/filament_label_holder.py`,
with a concave `R = 250 mm` rear saddle (`4.2 mm` center depth sweeping to
`5.89 mm` at the left/right edges) contoured to hug the gently curved front
wall of 4L filament cereal dryboxes for full-width double-sided tape contact.
Prints upright on Z = 0 with 0.0% overhangs and smooth XY curved perimeters.
"""

from __future__ import annotations

from build123d import Part

from models.lib.filament_labels import build_label_holder_curved


def build() -> Part:
    return build_label_holder_curved()


if __name__ == "__main__":
    model = build()
    bb = model.bounding_box()
    print(f"filament_label_holder_curved: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
