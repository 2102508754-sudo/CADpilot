"""Solid modeling features: extrude, hole, fillet."""

from typing import Dict, Any, List
from ..units import mm_to_cm, bounding_box_cm_to_mm
from ..errors import InvalidParamsError, GeometryError, EntityNotFoundError, NoActiveDesignError
from .sketch import resolve_sketch_plane

try:
    import adsk.core
    import adsk.fusion
    IN_FUSION = True
except ImportError:
    IN_FUSION = False


def extrude_profile(params: Dict[str, Any]) -> Dict[str, Any]:
    """Extrudes a sketch profile by distance_mm."""
    if not IN_FUSION:
        raise RuntimeError("extrude_profile called in non-Fusion environment without mock.")

    app = adsk.core.Application.get()
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise NoActiveDesignError(tool="extrude_profile")
    root_comp = design.rootComponent

    profile_id = params.get("profile_id", "all")
    distance_mm = float(params.get("distance", 10.0))
    if distance_mm == 0:
        raise InvalidParamsError(
            message="Extrusion distance cannot be 0mm.",
            hint="Provide a non-zero extrusion distance in mm (e.g., 4.0).",
            tool="extrude_profile"
        )

    operation_str = str(params.get("operation", "new_body")).lower()
    op_map = {
        "new_body": adsk.fusion.FeatureOperations.NewBodyFeatureOperation,
        "join": adsk.fusion.FeatureOperations.JoinFeatureOperation,
        "cut": adsk.fusion.FeatureOperations.CutFeatureOperation,
    }
    if operation_str not in op_map:
        raise InvalidParamsError(
            message=f"Unsupported extrusion operation '{operation_str}'.",
            hint="Supported operations are 'new_body', 'join', and 'cut'.",
            tool="extrude_profile"
        )
    op = op_map[operation_str]

    # Locate profile
    target_profile = None
    if profile_id == "all" or ":" not in str(profile_id):
        if root_comp.sketches.count > 0:
            last_sketch = root_comp.sketches.item(root_comp.sketches.count - 1)
            if last_sketch.profiles.count > 0:
                target_profile = last_sketch.profiles.item(0)
    else:
        sk_name, p_idx_str = str(profile_id).split(":", 1)
        for sk in root_comp.sketches:
            if sk.name == sk_name:
                idx = int(p_idx_str.replace("prof_", ""))
                if idx < sk.profiles.count:
                    target_profile = sk.profiles.item(idx)
                break

    if not target_profile:
        raise EntityNotFoundError(entity_token=str(profile_id), tool="extrude_profile")

    extrudes = root_comp.features.extrudeFeatures
    distance_val = adsk.core.ValueInput.createByReal(mm_to_cm(distance_mm))
    ext_input = extrudes.createInput(target_profile, op)
    ext_input.setDistanceExtent(False, distance_val)

    try:
        ext_feat = extrudes.add(ext_input)
    except Exception as e:
        raise GeometryError(
            message=f"Failed to create extrusion: {str(e)}",
            hint="Check that the profile is planar and non-self-intersecting.",
            tool="extrude_profile"
        )

    # Gather resulting body IDs and bounding box
    body_ids = [b.name for b in root_comp.bRepBodies]
    bbox = root_comp.boundingBox
    bbox_dict = bounding_box_cm_to_mm(
        [bbox.minPoint.x, bbox.minPoint.y, bbox.minPoint.z],
        [bbox.maxPoint.x, bbox.maxPoint.y, bbox.maxPoint.z]
    )

    return {
        "status": "success",
        "feature_id": ext_feat.name,
        "body_ids": body_ids,
        "bounding_box": bbox_dict
    }


def cut_hole(params: Dict[str, Any]) -> Dict[str, Any]:
    """Cuts a hole through a body at position [x, y] in mm with diameter and depth."""
    if not IN_FUSION:
        raise RuntimeError("cut_hole called in non-Fusion environment without mock.")

    app = adsk.core.Application.get()
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise NoActiveDesignError(tool="cut_hole")
    root_comp = design.rootComponent

    pos = params.get("position", [0.0, 0.0])
    if not isinstance(pos, (list, tuple)) or len(pos) < 2:
        raise InvalidParamsError(
            message=f"Invalid hole position '{pos}'.",
            hint="Provide 'position' as a 2-element [x, y] list in mm.",
            tool="cut_hole"
        )

    diam_mm = float(params.get("diameter", 3.0))
    if diam_mm <= 0:
        raise InvalidParamsError(
            message=f"Hole diameter must be positive, got {diam_mm}mm.",
            hint="Provide a positive hole diameter in mm (e.g., 3.0).",
            tool="cut_hole"
        )

    depth_val = params.get("depth", "through")
    face_param = params.get("face", "top")

    if root_comp.bRepBodies.count == 0:
        raise GeometryError(
            message="Cannot cut hole: no solid bodies exist in the design.",
            hint="Create a base solid first by calling create_sketch and extrude_profile.",
            tool="cut_hole"
        )

    sketch_target = resolve_sketch_plane(root_comp, face_param, tool_name="cut_hole")
    sk = root_comp.sketches.add(sketch_target)
    center_pt = adsk.core.Point3D.create(mm_to_cm(pos[0]), mm_to_cm(pos[1]), 0.0)
    sk.sketchCurves.sketchCircles.addByCenterRadius(center_pt, mm_to_cm(diam_mm / 2.0))

    if sk.profiles.count == 0:
        raise GeometryError(
            message="Hole circle sketch produced no enclosed profile.",
            hint="Check hole position coordinates relative to target face boundaries.",
            tool="cut_hole"
        )

    hole_prof = sk.profiles.item(0)
    extrudes = root_comp.features.extrudeFeatures

    ext_input = extrudes.createInput(hole_prof, adsk.fusion.FeatureOperations.CutFeatureOperation)
    if depth_val == "through":
        extent = adsk.fusion.ThroughAllExtentDefinition.create()
        if isinstance(sketch_target, adsk.fusion.BRepFace):
            extent_set = ext_input.setOneSideExtent(
                extent, adsk.fusion.ExtentDirections.NegativeExtentDirection
            )
        else:
            extent_set = ext_input.setTwoSidesExtent(
                extent, adsk.fusion.ThroughAllExtentDefinition.create()
            )
        if not extent_set:
            raise GeometryError(
                message="Fusion could not configure the through-all hole cut.",
                hint="Select a planar face on the target body and check the hole position.",
                tool="cut_hole"
            )
    else:
        d_cm = abs(mm_to_cm(float(depth_val)))
        # Sketching on a BRepFace extrudes into body along -normal; construction plane uses symmetric cut
        if isinstance(sketch_target, adsk.fusion.BRepFace):
            d_val = adsk.core.ValueInput.createByReal(-d_cm)
            ext_input.setDistanceExtent(False, d_val)
        else:
            d_val = adsk.core.ValueInput.createByReal(d_cm)
            ext_input.setDistanceExtent(True, d_val)

    try:
        hole_feat = extrudes.add(ext_input)
    except Exception as e:
        raise GeometryError(
            message=f"Hole cut failed: {str(e)}",
            hint="Ensure hole position lies completely within body boundaries and does not intersect edge boundaries.",
            tool="cut_hole"
        )

    bbox = root_comp.boundingBox
    bbox_dict = bounding_box_cm_to_mm(
        [bbox.minPoint.x, bbox.minPoint.y, bbox.minPoint.z],
        [bbox.maxPoint.x, bbox.maxPoint.y, bbox.maxPoint.z]
    )

    return {
        "status": "success",
        "feature_id": hole_feat.name,
        "hole_count": 1,
        "bounding_box": bbox_dict
    }


def apply_fillet(params: Dict[str, Any]) -> Dict[str, Any]:
    """Applies a fillet of radius_mm to target edges."""
    if not IN_FUSION:
        raise RuntimeError("apply_fillet called in non-Fusion environment without mock.")

    app = adsk.core.Application.get()
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        raise NoActiveDesignError(tool="apply_fillet")
    root_comp = design.rootComponent

    radius_mm = float(params.get("radius", 1.0))
    if radius_mm <= 0:
        raise InvalidParamsError(
            message=f"Fillet radius must be strictly positive, got {radius_mm}mm.",
            hint="Specify a positive fillet radius (e.g., 1.5mm).",
            tool="apply_fillet"
        )

    target = params.get("target", "all_vertical_edges")
    edge_collection = adsk.core.ObjectCollection.create()
    target_tokens = set(target) if isinstance(target, list) else None

    for b in root_comp.bRepBodies:
        for edge in b.edges:
            if target == "all_vertical_edges":
                start_pt = edge.startVertex.geometry
                end_pt = edge.endVertex.geometry
                dx = abs(start_pt.x - end_pt.x)
                dy = abs(start_pt.y - end_pt.y)
                dz = abs(start_pt.z - end_pt.z)
                if dx < 1e-4 and dy < 1e-4 and dz > 1e-4:
                    edge_collection.add(edge)
            elif target == "all_horizontal_edges":
                start_pt = edge.startVertex.geometry
                end_pt = edge.endVertex.geometry
                if abs(start_pt.z - end_pt.z) < 1e-4:
                    edge_collection.add(edge)
            elif target == "all_edges":
                edge_collection.add(edge)
            elif target_tokens is not None:
                if str(edge.tempId) in target_tokens or edge.entityToken in target_tokens:
                    edge_collection.add(edge)
            else:
                if str(edge.tempId) == str(target) or edge.entityToken == str(target):
                    edge_collection.add(edge)

    if edge_collection.count == 0:
        raise EntityNotFoundError(entity_token=str(target), tool="apply_fillet")

    fillets = root_comp.features.filletFeatures
    fillet_input = fillets.createInput()
    radius_val = adsk.core.ValueInput.createByReal(mm_to_cm(radius_mm))
    fillet_input.addConstantRadiusEdgeSet(edge_collection, radius_val, True)

    try:
        fillet_feat = fillets.add(fillet_input)
    except Exception as e:
        raise GeometryError(
            message=f"Fillet creation failed for radius {radius_mm}mm: {str(e)}",
            hint=f"Radius {radius_mm}mm is likely too large for the adjacent geometry or corner topology. Try a smaller radius (e.g. {round(radius_mm * 0.4, 1)}mm).",
            tool="apply_fillet"
        )

    return {
        "status": "success",
        "feature_id": fillet_feat.name,
        "radius_mm": radius_mm,
        "edges_filleted": edge_collection.count
    }

