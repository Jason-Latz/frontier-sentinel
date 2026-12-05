"""Build dashboard/geo/gueckedou.geojson from an OpenStreetMap extract (run once, output is committed).

Usage:
  curl -L -o /tmp/guinea.osm.pbf https://download.geofabrik.de/africa/guinea-latest.osm.pbf
  uv run --python 3.12 --with osmium --with shapely python dashboard/tools/build_villages.py /tmp/guinea.osm.pbf

Data (c) OpenStreetMap contributors, ODbL 1.0.
"""

import json
import sys
from pathlib import Path

import osmium
from shapely import wkb
from shapely.geometry import mapping

PREFECTURE_RELATION = 3401661  # Gueckedou prefecture, Nzerekore region, Guinea
PLACES = {"city", "town", "village", "hamlet"}
OUT = Path(__file__).resolve().parents[1] / "geo" / "gueckedou.geojson"


def main(pbf: str) -> None:
    factory = osmium.geom.WKBFactory()
    prefecture = None
    subprefectures = []
    for obj in osmium.FileProcessor(pbf).with_areas().with_filter(osmium.filter.KeyFilter("boundary")):
        if not obj.is_area() or obj.tags.get("boundary") != "administrative":
            continue
        if obj.from_way():
            continue
        rel_id = obj.orig_id()
        try:
            geom = wkb.loads(factory.create_multipolygon(obj), hex=True)
        except Exception:
            continue
        if rel_id == PREFECTURE_RELATION:
            prefecture = geom
        elif obj.tags.get("admin_level") == "8":
            subprefectures.append((rel_id, obj.tags.get("name", ""), geom))
    if prefecture is None:
        sys.exit("prefecture boundary not found")
    subprefectures = [s for s in subprefectures if prefecture.buffer(0.01).contains(s[2].representative_point())]

    villages = []
    for obj in osmium.FileProcessor(pbf, osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("place")):
        place = obj.tags.get("place")
        name = obj.tags.get("name")
        if place not in PLACES or not name:
            continue
        from shapely.geometry import Point

        pt = Point(obj.location.lon, obj.location.lat)
        if not prefecture.contains(pt):
            continue
        villages.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(pt.x, 5), round(pt.y, 5)]},
            "properties": {"kind": "village", "name": name, "osm_id": f"node/{obj.id}", "place": place,
                           "population": obj.tags.get("population")},
        })
    villages.sort(key=lambda f: f["properties"]["name"])

    features = [{"type": "Feature", "geometry": mapping(prefecture.simplify(0.002)),
                 "properties": {"kind": "prefecture", "name": "Gueckedou", "osm_id": f"relation/{PREFECTURE_RELATION}"}}]
    for rel_id, name, geom in subprefectures:
        features.append({"type": "Feature", "geometry": mapping(geom.simplify(0.002)),
                         "properties": {"kind": "subprefecture", "name": name, "osm_id": f"relation/{rel_id}"}})
    features += villages
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection",
                               "attribution": "(c) OpenStreetMap contributors, ODbL 1.0",
                               "features": features}, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote {OUT}: {len(villages)} places, {len(subprefectures)} sub-prefectures")


if __name__ == "__main__":
    main(sys.argv[1])
