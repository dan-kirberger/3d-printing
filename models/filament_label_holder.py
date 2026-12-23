"""Filament Container Label Holder Frame (58.0 x 4.2 x 18.0 mm, 0% supports).

Exact 1:1 parametric reproduction of the slide-in beveled label holder clip/frame
that attaches to filament dry-box containers (with double-sided tape or adhesive)
and retains any of the `models/filament_label_*.py` cards with `0.256 mm`
perpendicular dovetail flank clearance.
"""

from __future__ import annotations

from build123d import Part

from models.lib.filament_labels import build_label_holder


def build() -> Part:
    return build_label_holder()


if __name__ == "__main__":
    model = build()
    bb = model.bounding_box()
    print(f"filament_label_holder: {bb.size.X:.2f} x {bb.size.Y:.2f} x {bb.size.Z:.2f} mm")
