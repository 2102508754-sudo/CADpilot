"""Sketch creation tool for CADPilot Bridge."""

from typing import Dict, Any, List
from ..units import mm_to_cm, area_cm2_to_mm2, bounding_box_cm_to_mm
from ..errors import InvalidParamsError, EntityNotFoundError, NoActiveDesignError

try:
    import adsk.core
    import adsk.fusion
    IN_FUSION = True
except ImportError:
    IN_FUSION = False


def resolve_sketch_plane(root_comp: Any, plane_param: str, tool_name: str = "create_sketch") -> Any:
    """Resolve a plane name ('xy', 'xz', 'yz', 'top') or face token into a Fusion plane/face."""
    raw = str(plane_param or "xy").strip()
    low = raw.lower()

    if low == "xy":
        return root_comp.xYConstructionPlane
    if low == "xz":
        return root_comp.xZConstructionPlane
    if low == "yz":
        return root_comp.yZConstructionPlane
    if low == "top":
        top_face = None
        max_z = -1e9
        for b in root_comp.bRepBodies:
            for f in b.faces:
                if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType:
                    pt = f.centroid
                    if pt.z > max_z:
                        max_z = pt.z
                        top_face = f
        return top_face if top_face else root_comp.xYConstructionPlane

    for b in root_comp.bRepBodies:
        for f in b.faces:
            if str(f.tempId) == raw or f.entityToken == raw:
                return f

    raise EntityNotFoundError(entity_token=raw, tool=tool_name)


def create_sketch(params: Dict[str, Any]) -> Dict[str, Any]:
    """Creates a 2D sketch on a plane and draws geometry (rectangles, circles, polygons).

    Params:
        plane: "xy" | "xz" | "yz" | "top" | "<face_token>"
        shapes: List of shape dicts:
            - {"type": "rectangle", "center": [x, y], "width": w, "height": h}
            - {"type": "rectangle", "corner1": [x1, y1], "corner2": [x2, y2]}
            - {"type": "circle", "center": [x, y], "diameter": d}
            - {"type": "polygon", "points": [[x1, y1], [x2, y2], ...]}
    """
    if not IN_FUSION:
        # Mock behavior handled in mock/mock_bridge.py
        raise RuntimeError("create_sketch called in non-Fusion environment without mock.")

    app = adsk.core.Application.get()
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise NoActiveDesignError(tool="create_sketch")

    root_comp = design.rootComponent
    target_plane = resolve_sketch_plane(root_comp, params.get("plane", "xy"), tool_name="create_sketch")

    sketches = root_comp.sketches
    sketch = sketches.add(target_plane)
    sketch_lines = sketch.sketchCurves.sketchLines
    sketch_circles = sketch.sketchCurves.sketchCircles

    shapes = params.get("shapes", [])
    if not shapes:
        raise InvalidParamsError(
            message="No shapes specified in 'create_sketch' params.",
            hint="Provide a list of shapes, e.g. [{'type': 'rectangle', 'center': [0, 0], 'width': 42.3, 'height': 42.3}].",
            tool="create_sketch"
        )

    for shape in shapes:
        stype = shape.get("type", "").lower()
        if stype == "rectangle":
            if "center" in shape and "width" in shape and "height" in shape:
                cx, cy = shape["center"]
                w, h = shape["width"], shape["height"]
                x1 = mm_to_cm(cx - w / 2.0)
                y1 = mm_to_cm(cy - h / 2.0)
                x2 = mm_to_cm(cx + w / 2.0)
                y2 = mm_to_cm(cy + h / 2.0)
            elif "corner1" in shape and "corner2" in shape:
                x1 = mm_to_cm(shape["corner1"][0])
                y1 = mm_to_cm(shape["corner1"][1])
                x2 = mm_to_cm(shape["corner2"][0])
                y2 = mm_to_cm(shape["corner2"][1])
            else:
                raise InvalidParamsError(
                    message="Invalid rectangle definition.",
                    hint="Specify either {'center': [x,y], 'width': w, 'height': h} or {'corner1': [x1,y1], 'corner2': [x2,y2]}.",
                    tool="create_sketch"
                )

            pt1 = adsk.core.Point3D.create(x1, y1, 0.0)
            pt2 = adsk.core.Point3D.create(x2, y2, 0.0)
            sketch_lines.addTwoPointRectangle(pt1, pt2)

        elif stype == "circle":
            center = shape.get("center", [0.0, 0.0])
            diam_mm = float(shape.get("diameter", 10.0))
            if diam_mm <= 0:
                raise InvalidParamsError(
                    message=f"Circle diameter must be positive, got {diam_mm}mm.",
                    hint="Provide a positive diameter in mm.",
                    tool="create_sketch"
                )
            radius_cm = mm_to_cm(diam_mm / 2.0)
            center_pt = adsk.core.Point3D.create(mm_to_cm(center[0]), mm_to_cm(center[1]), 0.0)
            sketch_circles.addByCenterRadius(center_pt, radius_cm)

        elif stype == "polygon":
            points = shape.get("points", [])
            if not isinstance(points, list) or len(points) < 3:
                raise InvalidParamsError(
                    message="Polygon requires at least 3 [x, y] points.",
                    hint="Provide 'points': [[x1, y1], [x2, y2], [x3, y3], ...] in mm.",
                    tool="create_sketch"
                )
            pts_3d = [adsk.core.Point3D.create(mm_to_cm(p[0]), mm_to_cm(p[1]), 0.0) for p in points]
            for i in range(len(pts_3d)):
                sketch_lines.addByTwoPoints(pts_3d[i], pts_3d[(i + 1) % len(pts_3d)])

        else:
            raise InvalidParamsError(
                message=f"Unsupported shape type '{stype}' in create_sketch.",
                hint="Supported shape types are 'rectangle', 'circle', and 'polygon'.",
                tool="create_sketch"
            )

    # Collect generated profiles and bounding box
    profiles_out: List[Dict[str, Any]] = []
    sketch_id = sketch.name

    for idx, prof in enumerate(sketch.profiles):
        area_mm2 = area_cm2_to_mm2(prof.areaProperties().area)
        prof_token = f"{sketch_id}:prof_{idx}"
        profiles_out.append({
            "profile_id": prof_token,
            "index": idx,
            "area_mm2": round(area_mm2, 2)
        })

    bbox = sketch.boundingBox
    bbox_dict = bounding_box_cm_to_mm(
        [bbox.minPoint.x, bbox.minPoint.y, bbox.minPoint.z],
        [bbox.maxPoint.x, bbox.maxPoint.y, bbox.maxPoint.z]
    )

    return {
        "status": "success",
        "sketch_id": sketch_id,
        "profiles": profiles_out,
        "bounding_box": bbox_dict
    }

