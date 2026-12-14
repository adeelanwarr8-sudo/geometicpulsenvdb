"""Turn a raw Lastkajen GeoPackage (one layer per NVDB feature type) into the
compact two-layer reference GeometicPulse ships with.

Usage:
  python prepare_reference.py <lastkajen.gpkg> referens_<omrade>.gpkg "Namn på området"
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gp_reference import build_from_lastkajen, save_compact  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    src, dst = sys.argv[1], sys.argv[2]
    name = sys.argv[3] if len(sys.argv) > 3 else Path(src).stem
    ref = build_from_lastkajen(src, name=name)
    if Path(dst).exists():
        Path(dst).unlink()
    save_compact(ref, dst)
    print(f"{len(ref.links)} länkdelar, {len(ref.events)} egenskapsrader -> {dst}")
