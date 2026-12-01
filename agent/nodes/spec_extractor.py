"""LangGraph Node 1: Spec Extractor.

Translates natural language user prompts and mechanical specifications into
a structured, validated TaskSpec. Supports both high-precision rule-based
extraction for standard CAD parts (NEMA 17/23, mounting plates, circular flanges,
linear arrays, PCD bolt circles, symmetric bolt patterns) and LLM-assisted extraction.
"""

import re
import math
from typing import Dict, Any, List, Optional, Callable
from agent.state import CADState, TaskSpec, HoleSpec, FilletSpec, ExportSpec


def extract_spec_from_text(prompt: str) -> TaskSpec:
    """Extracts a structured TaskSpec from natural language prompt."""
    prompt_lower = prompt.lower()
    spec = TaskSpec(raw_prompt=prompt)

    # 1. Base Part Type & Shape Detection (check L-bracket before NEMA 17/23 so NEMA L-brackets route here)
    if "l-bracket" in prompt_lower or "l bracket" in prompt_lower or "l-shaped" in prompt_lower:
        spec.part_type = "l_bracket"
        spec.shape_type = "l_profile"

        leg1_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*vertical\s*leg", prompt_lower) or \
                     re.search(r"vertical\s*leg\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
        leg2_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:horizontal|base)\s*leg", prompt_lower) or \
                     re.search(r"(?:horizontal|base)\s*leg\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
        both_legs_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*x\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*legs", prompt_lower)
        w_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*width", prompt_lower) or \
                  re.search(r"width\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
        t_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:wall\s*thickness|thickness|thick)", prompt_lower)

        if both_legs_match and not leg1_match and not leg2_match:
            leg1 = float(both_legs_match.group(1))
            leg2 = float(both_legs_match.group(2))
        else:
            leg1 = float(leg1_match.group(1)) if leg1_match else 50.0
            leg2 = float(leg2_match.group(1)) if leg2_match else 50.0
        width = float(w_match.group(1)) if w_match else 30.0
        thick = float(t_match.group(1)) if t_match else 4.0

        spec.dimensions = {
            "leg1": leg1,
            "leg2": leg2,
            "width": width,
            "thickness": thick
        }

        # Check for holes on base/vertical faces
        has_nema_vertical = False
        if "vertical" in prompt_lower and ("pilot" in prompt_lower or "nema" in prompt_lower):
            has_nema_vertical = True
            p_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:center\s*)?pilot", prompt_lower)
            p_dia = float(p_match.group(1)) if p_match else 22.0
            spec.holes.append(HoleSpec(
                position=[0.0, round(leg1 * 0.55, 2)],
                diameter=p_dia,
                depth="through",
                face="vertical",
                description="vertical pilot hole"
            ))
            if "31mm" in prompt_lower or "47.1mm" in prompt_lower or ("m3" in prompt_lower and "nema 17" in prompt_lower) or ("m5" in prompt_lower and "nema 23" in prompt_lower):
                sp = 47.1 if "47.1mm" in prompt_lower or "nema 23" in prompt_lower else 31.0
                hd = 5.0 if "nema 23" in prompt_lower else 3.0
                hs = sp / 2.0
                cy = leg1 * 0.55
                for hx, hy in [(-hs, cy - hs), (hs, cy - hs), (hs, cy + hs), (-hs, cy + hs)]:
                    spec.holes.append(HoleSpec(
                        position=[round(hx, 2), round(hy, 2)],
                        diameter=hd,
                        depth="through",
                        face="vertical",
                        description="vertical mount hole"
                    ))

        per_leg_match = re.search(r"(\d+)\s*x\s*m?(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:mounting\s*)?holes?\s*per\s*leg", prompt_lower)
        if per_leg_match:
            num = int(per_leg_match.group(1))
            dia = float(per_leg_match.group(2))
            for face_name, leg_len in (("vertical", leg1), ("horizontal", leg2)):
                for i in range(num):
                    offset_x = (i - (num - 1) / 2.0) * (width * 0.45) if num > 1 else 0.0
                    spec.holes.append(HoleSpec(
                        position=[round(offset_x, 2), round(leg_len * 0.5, 2)],
                        diameter=dia,
                        depth="through",
                        face=face_name,
                        description=f"{face_name} hole #{i+1}"
                    ))
        else:
            # Explicit vertical face/leg holes (non-NEMA)
            if not has_nema_vertical:
                vert_match = re.search(
                    r"(?:(\d+)\s*x\s*)?(?:a\s*)?(?:m)?(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:[\w-]+\s+){0,3}?holes?\s+on\s+(?:the\s+)?vertical\s*(?:face|leg)",
                    prompt_lower,
                )
                if vert_match:
                    num = int(vert_match.group(1)) if vert_match.group(1) else 1
                    dia = float(vert_match.group(2))
                    for i in range(num):
                        offset_x = (i - (num - 1) / 2.0) * (width * 0.45) if num > 1 else 0.0
                        spec.holes.append(HoleSpec(
                            position=[round(offset_x, 2), round(leg1 * 0.55, 2)],
                            diameter=dia,
                            depth="through",
                            face="vertical",
                            description=f"vertical hole #{i+1}"
                        ))

            # Explicit base / horizontal holes
            base_hole_match = re.search(
                r"(?:(\d+)\s*x\s*)?(?:m)?(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:base\s*(?:mounting\s*)?holes?|holes?\s+on\s+(?:the\s+)?(?:horizontal\s*)?(?:base|face))",
                prompt_lower,
            )
            if base_hole_match:
                num = int(base_hole_match.group(1)) if base_hole_match.group(1) else 1
                dia = float(base_hole_match.group(2))
                for i in range(num):
                    offset_x = (i - (num - 1) / 2.0) * (width * 0.45) if num > 1 else 0.0
                    spec.holes.append(HoleSpec(
                        position=[round(offset_x, 2), round(leg2 * 0.6, 2)],
                        diameter=dia,
                        depth="through",
                        face="horizontal",
                        description=f"base mounting hole #{i+1}"
                    ))
            elif not has_nema_vertical and not spec.holes:
                # Generic holes like "4x M6 bolt holes" or "6x M4 mounting holes"
                gen_hole_match = re.search(r"(\d+)\s*x\s*m?(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:bolt|mounting)?\s*holes?", prompt_lower)
                if gen_hole_match:
                    num = int(gen_hole_match.group(1))
                    dia = float(gen_hole_match.group(2))
                    n_vert = num // 2
                    n_horiz = num - n_vert
                    for face_name, cnt, leg_len in (("vertical", n_vert, leg1), ("horizontal", n_horiz, leg2)):
                        for i in range(cnt):
                            offset_x = (i - (cnt - 1) / 2.0) * (width * 0.35) if cnt > 1 else 0.0
                            spec.holes.append(HoleSpec(
                                position=[round(offset_x, 2), round(leg_len * 0.55, 2)],
                                diameter=dia,
                                depth="through",
                                face=face_name,
                                description=f"{face_name} hole #{i+1}"
                            ))

        fillet_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:corner\s*)?fillets?", prompt_lower)
        if fillet_match:
            spec.fillets = FilletSpec(radius=float(fillet_match.group(1)), target="all_edges", description="corner fillets")

        # Parse optional triangular stiffening gusset(s), e.g. "40mm x 40mm x 6mm triangular stiffening gusset"
        gusset_match = re.search(
            r"(?:(two|2|dual)\s+)?(\d+(?:\.\d+)?)\s*(?:mm)?\s*x\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*x\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:side\s*)?(?:triangular\s*)?(?:stiffening\s*)?gussets?",
            prompt_lower,
        )
        if gusset_match:
            g_count = 2 if (gusset_match.group(1) or "dual" in prompt_lower or "gussets" in prompt_lower) else 1
            spec.dimensions["gusset_count"] = float(g_count)
            spec.dimensions["gusset_size"] = float(gusset_match.group(2))
            spec.dimensions["gusset_thickness"] = float(gusset_match.group(4))

    elif "nema 17" in prompt_lower:
        spec.part_type = "mounting_plate"
        spec.shape_type = "rectangle"
        width = 42.3
        height = 42.3
        thick_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*thick(?:ness)?", prompt_lower)
        thickness = float(thick_match.group(1)) if thick_match else 4.0
        spec.dimensions = {"width": width, "height": height, "thickness": thickness}

        center_hole_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:center|pilot)", prompt_lower)
        center_diam = float(center_hole_match.group(1)) if center_hole_match else 22.0
        spec.holes.append(HoleSpec(
            position=[0.0, 0.0],
            diameter=center_diam,
            depth="through",
            face="xy",
            description="center pilot hole"
        ))

        mount_spacing_match = re.search(r"spaced\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*apart", prompt_lower)
        spacing = float(mount_spacing_match.group(1)) if mount_spacing_match else 31.0
        half_s = spacing / 2.0

        hole_diam_match = re.search(r"m(\d+(?:\.\d+)?)", prompt_lower)
        hole_diam = float(hole_diam_match.group(1)) if hole_diam_match else 3.0

        for i, (hx, hy) in enumerate([(-half_s, -half_s), (half_s, -half_s), (half_s, half_s), (-half_s, half_s)], 1):
            spec.holes.append(HoleSpec(
                position=[round(hx, 2), round(hy, 2)],
                diameter=hole_diam,
                depth="through",
                face="xy",
                description=f"mounting hole #{i}"
            ))

        fillet_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:corner\s*)?fillets?", prompt_lower)
        if fillet_match:
            spec.fillets = FilletSpec(radius=float(fillet_match.group(1)), target="all_vertical_edges", description="corner fillets")
        else:
            spec.fillets = FilletSpec(radius=2.0, target="all_vertical_edges", description="corner fillets")

    elif "nema 23" in prompt_lower:
        spec.part_type = "mounting_plate"
        spec.shape_type = "rectangle"
        spec.dimensions = {"width": 57.1, "height": 57.1, "thickness": 5.0}
        spec.holes.append(HoleSpec(position=[0.0, 0.0], diameter=38.1, depth="through", face="xy", description="center pilot hole"))
        half_s = 47.1 / 2.0
        for i, (hx, hy) in enumerate([(-half_s, -half_s), (half_s, -half_s), (half_s, half_s), (-half_s, half_s)], 1):
            spec.holes.append(HoleSpec(position=[round(hx, 2), round(hy, 2)], diameter=5.0, depth="through", face="xy", description=f"mounting hole #{i}"))
        spec.fillets = FilletSpec(radius=3.0, target="all_vertical_edges", description="corner fillets")

    elif ("standoff" in prompt_lower or "spacer" in prompt_lower) and "plate" not in prompt_lower:
        spec.part_type = "standoff"
        spec.shape_type = "circle"

        base_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:diameter\s*base\s*collar|circular\s*base)\s*\(\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:tall|thick)", prompt_lower)
        boss_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:diameter\s*)?(?:upper\s*|central\s*)?boss\s*(?:\(\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*tall|extending\s*to\s*(\d+(?:\.\d+)?)\s*(?:mm)?)", prompt_lower)

        if base_match and boss_match:
            base_d = float(base_match.group(1))
            base_h = float(base_match.group(2))
            boss_d = float(boss_match.group(1))
            if boss_match.group(2):
                boss_h = float(boss_match.group(2))
                total_h = base_h + boss_h
            else:
                total_h = float(boss_match.group(3))
                boss_h = total_h - base_h
            spec.dimensions = {
                "base_diameter": base_d,
                "base_height": base_h,
                "boss_diameter": boss_d,
                "boss_height": boss_h,
                "outer_diameter": base_d,
                "diameter": base_d,
                "height": total_h,
                "thickness": total_h,
            }
        else:
            od_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:outer\s*diameter|od|diameter|dia)", prompt_lower) or \
                       re.search(r"(?:outer\s*diameter|od|diameter)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
            h_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:height|tall|length)", prompt_lower) or \
                      re.search(r"(?:height|length)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)

            od = float(od_match.group(1)) if od_match else 10.0
            height = float(h_match.group(1)) if h_match else 15.0

            spec.dimensions = {
                "outer_diameter": od,
                "diameter": od,
                "height": height,
                "thickness": height
            }

        # Bore / central hole (prioritize explicit 'bore' over generic 'hole')
        bore_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:[\w-]+\s+){0,2}?bore", prompt_lower) or \
                     re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*hole", prompt_lower) or \
                     re.search(r"m(\d+(?:\.\d+)?)\s*(?:spacer|standoff)", prompt_lower)
        bore_dia = float(bore_match.group(1)) if bore_match else 3.2

        blind_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*deep", prompt_lower)
        bore_depth: Any = float(blind_match.group(1)) if blind_match and "through" not in prompt_lower else "through"

        spec.holes.append(HoleSpec(
            position=[0.0, 0.0],
            diameter=bore_dia,
            depth=bore_depth,
            face="top",
            description="concentric standoff bore"
        ))

        # Optional PCD holes on flanged standoff base
        if "pcd" in prompt_lower:
            pcd_cnt_m = re.search(r"(\d+)\s*x\s*m?(\d+(?:\.\d+)?)\s*(?:mm)?\s*holes?.*?(\d+(?:\.\d+)?)\s*(?:mm)?\s*pcd", prompt_lower)
            if pcd_cnt_m:
                cnt = int(pcd_cnt_m.group(1))
                hd = float(pcd_cnt_m.group(2))
                pcd_r = float(pcd_cnt_m.group(3)) / 2.0
                for i in range(cnt):
                    ang = (2.0 * math.pi / cnt) * i
                    spec.holes.append(HoleSpec(
                        position=[round(pcd_r * math.cos(ang), 2), round(pcd_r * math.sin(ang), 2)],
                        diameter=hd,
                        depth=spec.dimensions.get("base_height", "through"),
                        face="xy",
                        description=f"flange pcd hole #{i+1}"
                    ))

    else:
        spec.part_type = "mounting_plate"
        spec.shape_type = "rectangle"

        # Check for circular plate
        if "circle" in prompt_lower or "circular" in prompt_lower or "flange" in prompt_lower or "round plate" in prompt_lower:
            spec.shape_type = "circle"
            diam_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:circular\s*flange|circular\s*plate|round\s*flange|round\s*plate|circle|disc|disk)", prompt_lower) or \
                         re.search(r"(?:flange|plate|disc|disk)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:mm)?", prompt_lower) or \
                         re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:outer\s*diameter|od|diameter|dia)", prompt_lower)
            diam = float(diam_match.group(1)) if diam_match else 50.0
            thick_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*thick(?:ness)?", prompt_lower)
            thickness = float(thick_match.group(1)) if thick_match else 5.0
            spec.dimensions = {"diameter": diam, "thickness": thickness}
        else:
            # Parse rectangular dimensions
            dim_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:x|by|\*)\s*(\d+(?:\.\d+)?)\s*(?:mm)?(?:\s*(?:x|by|\*)\s*(\d+(?:\.\d+)?)\s*(?:mm)?)?", prompt_lower)
            if dim_match:
                w = float(dim_match.group(1))
                h = float(dim_match.group(2))
                t = float(dim_match.group(3)) if dim_match.group(3) else 5.0
                spec.dimensions = {"width": w, "height": h, "thickness": t}
            else:
                w_match = re.search(r"width\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
                h_match = re.search(r"height\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
                t_match = re.search(r"thickness\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
                w = float(w_match.group(1)) if w_match else 50.0
                h = float(h_match.group(1)) if h_match else 50.0
                t = float(t_match.group(1)) if t_match else 4.0
                spec.dimensions = {"width": w, "height": h, "thickness": t}

        # Parse Hole Depth (default through)
        depth_val: Any = "through"
        depth_match = re.search(r"depth\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*(?:mm)?", prompt_lower)
        if depth_match and "through" not in prompt_lower:
            depth_val = float(depth_match.group(1))

        # Parse Center Hole
        center_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:center|pilot|bore|concentric)\s*hole", prompt_lower) or \
                       re.search(r"center\s*(?:pilot|bore)?\s*hole\s*(?:of|with|diameter|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
        if center_match:
            cd = float(center_match.group(1))
            spec.holes.append(HoleSpec(position=[0.0, 0.0], diameter=cd, depth=depth_val, face="xy", description="center hole"))

        # Parse Linear Array Pattern (e.g. "2x3 grid of 4mm holes with 30mm pitch X and 20mm pitch Y", "linear array of 3x2 holes spaced 10mm in X and 15mm in Y")
        linear_match = re.search(r"(\d+)\s*(?:x|by)\s*(\d+)\s*(?:grid|linear\s*array|array)", prompt_lower) or \
                       re.search(r"(?:linear\s*array|grid|array)\s*(?:of)?\s*(\d+)\s*(?:x|by)\s*(\d+)", prompt_lower)
        if linear_match:
            rows = int(linear_match.group(1))
            cols = int(linear_match.group(2))

            px_match = re.search(r"(?:pitch\s*x|pitch-x|in\s*x)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower) or \
                       re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:pitch\s*x|in\s*x)", prompt_lower) or \
                       re.search(r"(?:spaced|pitch)\s*(\d+(?:\.\d+)?)", prompt_lower)
            py_match = re.search(r"(?:pitch\s*y|pitch-y|in\s*y)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower) or \
                       re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:pitch\s*y|in\s*y)", prompt_lower)

            pitch_x = float(px_match.group(1)) if px_match else 20.0
            pitch_y = float(py_match.group(1)) if py_match else pitch_x

            start_x = -((cols - 1) * pitch_x) / 2.0
            start_y = -((rows - 1) * pitch_y) / 2.0

            hole_d_match = re.search(r"(?:of\s*)?(\d+(?:\.\d+)?)\s*(?:mm)?\s*holes?", prompt_lower) or \
                           re.search(r"(?:diameter|dia|m)\s*(\d+(?:\.\d+)?)", prompt_lower)
            hole_d = float(hole_d_match.group(1)) if hole_d_match else 3.0

            for r_idx in range(rows):
                for c_idx in range(cols):
                    pos_x = round(start_x + c_idx * pitch_x, 2)
                    pos_y = round(start_y + r_idx * pitch_y, 2)
                    spec.holes.append(HoleSpec(
                        position=[pos_x, pos_y],
                        diameter=hole_d,
                        depth=depth_val,
                        face="xy",
                        description=f"array hole [{r_idx},{c_idx}]"
                    ))

        # Parse PCD (Pitch Circle Diameter / Bolt Circle)
        elif "pcd" in prompt_lower or "bolt circle" in prompt_lower or "pitch circle" in prompt_lower:
            count_match = re.search(r"(\d+)\s*(?:x\s*)?(?:(\d+(?:\.\d+)?)\s*(?:mm)?\s*)?holes?.*?(?:pcd|bolt\s*circle|pitch\s*circle)", prompt_lower) or \
                          re.search(r"(?:pcd|bolt\s*circle|pitch\s*circle).*?(\d+)\s*holes?", prompt_lower)
            count = int(count_match.group(1)) if count_match else 4

            hole_d = 3.0
            if count_match and count_match.lastindex and count_match.lastindex >= 2 and count_match.group(2):
                hole_d = float(count_match.group(2))
            else:
                hd_search = re.search(r"(?:m(\d+(?:\.\d+)?)\s*holes?|(\d+(?:\.\d+)?)\s*(?:mm)?\s*holes?)", prompt_lower)
                if hd_search:
                    val = hd_search.group(1) or hd_search.group(2)
                    hole_d = float(val)

            pcd_d_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:bolt\s*circle\s*pcd|bolt\s*circle|pcd|pitch\s*circle)", prompt_lower) or \
                          re.search(r"(?:pcd|bolt\s*circle|pitch\s*circle)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
            pcd_diam = float(pcd_d_match.group(1)) if pcd_d_match else 50.0
            pcd_r = pcd_diam / 2.0

            for i in range(count):
                angle = (2.0 * math.pi / count) * i
                hx = round(pcd_r * math.cos(angle), 2)
                hy = round(pcd_r * math.sin(angle), 2)
                spec.holes.append(HoleSpec(
                    position=[hx, hy],
                    diameter=hole_d,
                    depth=depth_val,
                    face="xy",
                    description=f"pcd hole #{i+1}"
                ))

        # Parse Symmetric / Corner Hole Pattern (e.g. 4x M3 or 4 holes spaced X mm apart)
        else:
            pattern_match = re.search(r"bolt\s*pattern\s*(\d+(?:\.\d+)?)\s*(?:x|by)\s*(\d+(?:\.\d+)?)", prompt_lower)
            spaced_match = re.search(r"spaced\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*apart", prompt_lower)
            if pattern_match or spaced_match:
                if pattern_match:
                    sp_x = float(pattern_match.group(1))
                    sp_y = float(pattern_match.group(2))
                else:
                    sp_x = float(spaced_match.group(1))  # type: ignore
                    sp_y = sp_x

                half_sx = sp_x / 2.0
                half_sy = sp_y / 2.0
                hole_d_match = re.search(r"(?:\d+\s*x\s*)?m(\d+(?:\.\d+)?)", prompt_lower) or \
                               re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:mount(?:ing)?|corner)\s*holes?", prompt_lower)
                hole_d = float(hole_d_match.group(1)) if hole_d_match else 3.0
                for i, (hx, hy) in enumerate([(-half_sx, -half_sy), (half_sx, -half_sy), (half_sx, half_sy), (-half_sx, half_sy)], 1):
                    spec.holes.append(HoleSpec(
                        position=[round(hx, 2), round(hy, 2)],
                        diameter=hole_d,
                        depth=depth_val,
                        face="xy",
                        description=f"mounting hole #{i}"
                    ))

        # Parse Fillet
        fillet_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*(?:corner\s*)?fillets?", prompt_lower) or \
                       re.search(r"fillets?\s*(?:of|radius|=|:)?\s*(\d+(?:\.\d+)?)", prompt_lower)
        if fillet_match:
            r = float(fillet_match.group(1))
            spec.fillets = FilletSpec(radius=r, target="all_vertical_edges", description="exterior fillets")

    # Parse Export Target
    export_match = re.search(r"export(?:\s*to|\s*as)?\s*([/\w\.-]+\.(?:step|stl|f3d))", prompt_lower)
    if export_match:
        out_path = export_match.group(1)
        fmt = "step"
        if out_path.endswith(".stl"):
            fmt = "stl"
        elif out_path.endswith(".f3d"):
            fmt = "f3d"
        spec.export = ExportSpec(format=fmt, output_path=out_path)
    elif "step" in prompt_lower or "export" in prompt_lower:
        spec.export = ExportSpec(format="step", output_path="/tmp/cadpilot_output.step")

    return spec


def spec_extractor_node(state: CADState, llm_callable: Optional[Callable[[str], str]] = None) -> CADState:
    """LangGraph node: transforms prompt into structured TaskSpec.

    Updates:
        state["spec"]: TaskSpec dict
        state["status"]: "checking"
    """
    prompt = state.get("prompt", "")
    if not prompt:
        state["error"] = "Prompt cannot be empty"
        state["status"] = "failed"
        return state

    try:
        spec = extract_spec_from_text(prompt)
        state["spec"] = spec.to_dict()
        state["status"] = "checking"
    except Exception as e:
        state["error"] = f"Spec extraction failed: {str(e)}"
        state["status"] = "failed"

    return state
