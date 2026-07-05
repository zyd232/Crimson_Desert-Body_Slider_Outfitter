"""
Body Slider Outfitter - Character Pack Importer

Responsibilities:
- Validate Character Pack (.zip) structure.
- Extract original_body, target_body, and char_config files
  from a Body Slider Pro exported Character Pack into the project.
- Provide a clean API for the UI layer to call.
- Export Character & Outfits Pack with:
  - streaming ZIP write (lower memory),
  - optimized compression,
  - correct file timestamps.
"""

import json
import logging
import os
import shutil
import tempfile
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Dict, List, Optional, Set, Tuple

from .version import get_version
from .zip_utils import create_zip, is_zip, read_zip_string


class CharacterPackError(Exception):
    """Raised when Character Pack validation or import fails."""
    pass


def get_paths_to_clean(character_id: str, resource_dir: str) -> List[str]:
    existing_paths: List[str] = []

    path = os.path.join(resource_dir, "exported_outfit", character_id)
    if os.path.isdir(path):
        existing_paths.append(f"exported_outfit/{character_id}")

    ep_dir = os.path.join(resource_dir, "exported_pack")
    if os.path.isdir(ep_dir):
        try:
            ep_found: List[str] = []
            ep_path = os.path.join(ep_dir, character_id)
            if os.path.isdir(ep_path):
                ep_found.append(character_id)
            for name in os.listdir(ep_dir):
                if name.startswith(character_id) and name not in ep_found:
                    ep_found.append(name)
            if ep_found:
                existing_paths.append(f"exported_pack/{'+'.join(ep_found)}")
        except Exception:
            pass

    path = os.path.join(resource_dir, "original_body", character_id)
    if os.path.isdir(path):
        existing_paths.append(f"original_body/{character_id}")

    path = os.path.join(resource_dir, "target_body", character_id)
    if os.path.isdir(path):
        existing_paths.append(f"target_body/{character_id}")

    path = os.path.join(resource_dir, "original_outfit", character_id)
    if os.path.isdir(path):
        existing_paths.append(f"original_outfit/{character_id}")

    path = os.path.join(resource_dir, "outfit_config", f"{character_id}.json")
    if os.path.isfile(path):
        existing_paths.append(f"outfit_config/{character_id}.json")

    path = os.path.join(resource_dir, "char_config", f"{character_id}.json")
    if os.path.isfile(path):
        existing_paths.append(f"char_config/{character_id}.json")

    return existing_paths


def clean_character_data(character_id: str, resource_dir: str) -> None:
    def _rm_dir(path: str) -> None:
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)

    def _rm_file(path: str) -> None:
        if os.path.isfile(path):
            os.remove(path)

    _rm_dir(os.path.join(resource_dir, "exported_outfit", character_id))

    ep_dir = os.path.join(resource_dir, "exported_pack")
    if os.path.isdir(ep_dir):
        _rm_dir(os.path.join(ep_dir, character_id))
        try:
            for name in os.listdir(ep_dir):
                if name.startswith(character_id):
                    p = os.path.join(ep_dir, name)
                    try:
                        if os.path.isfile(p):
                            os.remove(p)
                        else:
                            shutil.rmtree(p, ignore_errors=True)
                    except Exception:
                        pass
        except Exception:
            pass

    _rm_dir(os.path.join(resource_dir, "original_body", character_id))
    _rm_dir(os.path.join(resource_dir, "target_body", character_id))
    _rm_dir(os.path.join(resource_dir, "original_outfit", character_id))
    _rm_file(os.path.join(resource_dir, "outfit_config", f"{character_id}.json"))
    _rm_file(os.path.join(resource_dir, "char_config", f"{character_id}.json"))


def validate_character_pack(zip_path: str) -> Tuple[List[str], Dict, Set[str]]:
    if not is_zip(zip_path):
        raise CharacterPackError("The selected file is not a valid ZIP archive.")

    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            names = {n.replace("\\", "/") for n in z.namelist()}

            if "pack_info.json" not in names:
                raise CharacterPackError(
                    "This archive does not match the Character Pack format (missing pack_info.json)."
                )

            pack_info = json.loads(read_zip_string(zip_path, z, "pack_info.json").decode("utf-8"))

            if not isinstance(pack_info, dict):
                raise CharacterPackError(
                    "This archive does not match the Character Pack format (pack_info.json is not an object)."
                )

            character_ids = pack_info.get("character_ids")
            entries = pack_info.get("entries")

            if not isinstance(character_ids, list) or not isinstance(entries, list):
                raise CharacterPackError(
                    "This archive does not match the Character Pack format (missing character_ids or entries)."
                )

            valid_ids: List[str] = []
            outfit_char_ids: Set[str] = set()
            for cid in character_ids:
                cfg = f"char_config/{cid}.json".replace("\\", "/")
                if cfg in names:
                    valid_ids.append(cid)
                    # Check if this character has outfit data in the pack
                    outfit_prefix = f"original_outfit/{cid}/".replace("\\", "/")
                    for entry_name in names:
                        if entry_name.startswith(outfit_prefix) and entry_name != outfit_prefix:
                            outfit_char_ids.add(cid)
                            break

            if not valid_ids:
                raise CharacterPackError(
                    "No valid character configuration found in this Character Pack."
                )

            return valid_ids, pack_info, outfit_char_ids

    except json.JSONDecodeError:
        raise CharacterPackError(
            "This archive does not match the Character Pack format (invalid pack_info.json)."
        )
    except CharacterPackError:
        raise
    except Exception as e:
        raise CharacterPackError(f"Failed to read Character Pack: {e}")


def import_character_pack(
    zip_path: str,
    character_id: str,
    resource_dir: str,
) -> str:
    original_body_dir = os.path.join(resource_dir, "original_body")
    target_body_dir = os.path.join(resource_dir, "target_body")
    original_outfit_dir = os.path.join(resource_dir, "original_outfit")
    exported_outfit_dir = os.path.join(resource_dir, "exported_outfit")
    char_config_dir = os.path.join(resource_dir, "char_config")

    if not is_zip(zip_path):
        raise CharacterPackError("The selected file is not a valid ZIP archive.")

    try:
        with zipfile.ZipFile(zip_path, "r") as z:
            all_entries = {n.replace("\\", "/") for n in z.namelist()}

            cfg_path = f"char_config/{character_id}.json".replace("\\", "/")
            if cfg_path not in all_entries:
                raise CharacterPackError(
                    f"Character config not found in pack: {cfg_path}"
                )

            char_cfg = json.loads(read_zip_string(zip_path, z, cfg_path).decode("utf-8"))
            char_info = char_cfg.get("character", {})
            sliders = char_cfg.get("sliders", {})

            if not isinstance(sliders, dict):
                raise CharacterPackError(
                    f"Invalid 'sliders' field in char_config for character_id '{character_id}'."
                )

            original_pac_rel = (char_info.get("original_pac_path") or "").replace("\\", "/")
            if not original_pac_rel:
                raise CharacterPackError(
                    f"Missing 'original_pac_path' in char_config for character_id '{character_id}'."
                )

            if original_pac_rel not in all_entries:
                raise CharacterPackError(
                    f"Original PAC not found in pack: {original_pac_rel}"
                )

            if original_pac_rel.startswith("original_mesh/"):
                rel_inside = original_pac_rel[len("original_mesh/"):]
            else:
                rel_inside = original_pac_rel

            dest_orig = os.path.normpath(os.path.join(original_body_dir, rel_inside))
            os.makedirs(os.path.dirname(dest_orig), exist_ok=True)
            _extract_bytes(read_zip_string(zip_path, z, original_pac_rel), dest_orig)

            paths_to_copy: List[str] = []
            for slider_key, slider_val in sliders.items():
                if not isinstance(slider_val, dict):
                    continue
                p = (slider_val.get("path") or "").replace("\\", "/")
                if p and p in all_entries and p not in paths_to_copy:
                    paths_to_copy.append(p)

            for src_rel in paths_to_copy:
                if src_rel.startswith("target_mesh/"):
                    rel_inside = src_rel[len("target_mesh/"):]
                else:
                    rel_inside = src_rel

                dest_tgt = os.path.normpath(os.path.join(target_body_dir, rel_inside))
                os.makedirs(os.path.dirname(dest_tgt), exist_ok=True)
                _extract_bytes(read_zip_string(zip_path, z, src_rel), dest_tgt)

            os.makedirs(char_config_dir, exist_ok=True)
            dest_cfg = os.path.join(char_config_dir, f"{character_id}.json")
            with open(dest_cfg, "w", encoding="utf-8") as f:
                json.dump(char_cfg, f, indent=2, ensure_ascii=False)

            # --- Import outfit data if present in the pack ---
            # Clean up existing outfit directories for this character
            _rm_dir(os.path.join(exported_outfit_dir, character_id))
            _rm_dir(os.path.join(original_outfit_dir, character_id))

            # Extract exported_outfit/{character_id}/
            exported_prefix = f"exported_outfit/{character_id}/"
            for entry in all_entries:
                if entry.startswith(exported_prefix):
                    rel_inside = entry[len(exported_prefix):]
                    if not rel_inside:
                        continue
                    dest = os.path.normpath(
                        os.path.join(exported_outfit_dir, character_id, rel_inside)
                    )
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    _extract_bytes(read_zip_string(zip_path, z, entry), dest)

            # Extract original_outfit/{character_id}/
            original_prefix = f"original_outfit/{character_id}/"
            for entry in all_entries:
                if entry.startswith(original_prefix):
                    rel_inside = entry[len(original_prefix):]
                    if not rel_inside:
                        continue
                    dest = os.path.normpath(
                        os.path.join(original_outfit_dir, character_id, rel_inside)
                    )
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    _extract_bytes(read_zip_string(zip_path, z, entry), dest)

            # Extract outfit_config/{character_id}.json if present in the pack
            outfit_config_entry = f"outfit_config/{character_id}.json"
            if outfit_config_entry in all_entries:
                outfit_config_dir = os.path.join(resource_dir, "outfit_config")
                os.makedirs(outfit_config_dir, exist_ok=True)
                dest = os.path.join(outfit_config_dir, f"{character_id}.json")
                _extract_bytes(read_zip_string(zip_path, z, outfit_config_entry), dest)

            # 兼容 Body Slider Pro 导出的角色包：转换 outfit_index.json 格式
            _normalize_external_pack_index(
                exported_outfit_dir, character_id
            )

            return dest_orig

    except CharacterPackError:
        raise
    except Exception as e:
        raise CharacterPackError(f"Failed to import character pack: {e}")


def _normalize_external_pack_index(
    exported_outfit_dir: str,
    character_id: str,
) -> None:
    """
    兼容外部程序（Body Slider Pro）导出的角色包，转换 outfit_index.json 格式。

    Body Slider Outfitter 使用 "outfitter_version" 字段和 "target_body" 路径前缀，
    而 Body Slider Pro 使用 "app_version" 字段和 "target_mesh" 路径前缀。
    此函数检测外部程序的格式并自动转换为 Outfitter 格式。

    转换规则：
    - 版本字段: "app_version" -> "outfitter_version"
    - 路径前缀: "target_mesh" -> "target_body"（在 target_body_folders 的 key 和 value 中）

    :param exported_outfit_dir: exported_outfit 目录的绝对路径
    :param character_id: 角色ID
    """
    index_path = os.path.join(exported_outfit_dir, character_id, "outfit_index.json")
    if not os.path.isfile(index_path):
        return

    try:
        with open(index_path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception:
        return

    if not isinstance(data, dict):
        return

    # Outfitter 原生包使用 outfitter_version，无需处理
    if "outfitter_version" in data:
        return

    # 外部程序包使用 app_version，需要转换
    if "app_version" not in data:
        return

    tb = data.get("target_body_folders", {})
    if not isinstance(tb, dict):
        return

    changed = False
    new_tb = {}
    for key, value in tb.items():
        new_key = key
        new_value = value
        # 将 key 中的 target_mesh 替换为 target_body
        if "target_mesh" in new_key:
            new_key = new_key.replace("target_mesh", "target_body")
            changed = True
        # 将 value 中的 target_mesh 替换为 target_body
        if "target_mesh" in new_value:
            new_value = new_value.replace("target_mesh", "target_body")
            changed = True
        new_tb[new_key] = new_value

    if not changed:
        return

    # 应用修改
    data["target_body_folders"] = new_tb
    # 将 app_version 重命名为 outfitter_version
    data["outfitter_version"] = data.pop("app_version", "")

    # 写回文件
    try:
        with open(index_path, "w", encoding="utf-8-sig") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.warning("Failed to normalize external pack index: %s", e)


def _rm_dir(path: str) -> None:
    """Remove a directory recursively if it exists."""
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)


def _extract_bytes(data: bytes, dest_path: str) -> None:
    """Write raw bytes to a destination file."""
    with open(dest_path, "wb") as dst:
        dst.write(data)


def _extract_file(z: zipfile.ZipFile, src_path: str, dest_path: str) -> None:
    src_path = src_path.replace("\\", "/")
    with z.open(src_path) as src, open(dest_path, "wb") as dst:
        shutil.copyfileobj(src, dst, length=1 * 1024 * 1024)


def _collect_files(directory: str) -> List[str]:
    if not os.path.isdir(directory):
        return []
    files = []
    for root, _, filenames in os.walk(directory):
        for fn in filenames:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, os.path.dirname(directory))
            files.append(rel.replace("\\", "/"))
    return files


def _find_original_pac_for_obj(
    obj_path: str,
    exported_outfit_dir: str,
    original_outfit_dir: str,
    target_body_dir: Optional[str] = None,
    debug: bool = False,
) -> Optional[str]:
    """
    Find the original .pac file that corresponds to an exported .obj file.

    Algorithm:
    1. Parse the exported path: {char_id}/{slider_path}/{mod_path}/{file}.obj
    2. Use target_body directory structure to determine where slider_path ends
       and mod_path begins.
    3. Build candidate: original_outfit/{char_id}/{mod_path}/{file}.pac
    4. Fallback: If target_body matching fails (e.g., Penetration Fix has no
       target_body, or custom sliders have non-standard paths), try all
       possible split points between slider_path and mod_path until a valid
       .pac file is found.
    """
    try:
        rel = os.path.relpath(obj_path, exported_outfit_dir).replace("\\", "/")
        parts = rel.split("/")

        if len(parts) < 3:
            if debug:
                return {"reason": "too_few_path_segments", "rel": rel}
            return None

        char_id = parts[0]

        # Helper: build candidate PAC path for a given rest_start
        def _build_candidate(rest_start: int):
            if rest_start >= len(parts):
                return None
            mod_path_and_file = "/".join(parts[rest_start:])
            last_segment = mod_path_and_file.rsplit("/", 1)[-1]
            file_name_no_ext, _ = os.path.splitext(last_segment)
            segments = mod_path_and_file.split("/")
            mod_path = "/".join(segments[:-1]) if len(segments) > 1 else ""

            if mod_path:
                return os.path.join(
                    original_outfit_dir, char_id, mod_path, file_name_no_ext + ".pac"
                )
            else:
                return os.path.join(
                    original_outfit_dir, char_id, file_name_no_ext + ".pac"
                )

        # Phase 1: Try target_body-based matching (original logic)
        slider_path_parts = []
        candidate_base = target_body_dir and os.path.join(target_body_dir, char_id)

        if candidate_base and os.path.isdir(candidate_base):
            current = candidate_base
            for p in parts[1:]:
                candidate_dir = os.path.join(current, p)
                if os.path.isdir(candidate_dir):
                    slider_path_parts.append(p)
                    current = candidate_dir
                else:
                    matched = False
                    try:
                        for entry in os.listdir(current):
                            if entry.startswith(p):
                                name, _ = os.path.splitext(entry)
                                slider_path_parts.append(name)
                                matched = True
                                break
                    except OSError:
                        pass
                    if matched:
                        break
                    else:
                        break

        slider_path = "/".join(slider_path_parts) if slider_path_parts else None

        if slider_path:
            rest_start = 1 + len(slider_path_parts)
        else:
            rest_start = 2

        candidate = _build_candidate(rest_start)
        if candidate and os.path.isfile(candidate):
            return candidate

        # Phase 2: Fallback — try all possible split points
        # This handles cases where target_body matching fails, such as:
        # - Penetration Fix: exported path has "custom/penetration_fix" but no target_body
        # - Custom sliders: target_body structure doesn't match exported path
        for fallback_rest_start in range(2, len(parts)):
            fb_candidate = _build_candidate(fallback_rest_start)
            if fb_candidate and os.path.isfile(fb_candidate):
                if debug:
                    return {
                        "reason": "fallback_match",
                        "rel": rel,
                        "slider_path": slider_path,
                        "rest_start": fallback_rest_start,
                        "candidate": fb_candidate,
                    }
                return fb_candidate

        if debug:
            return {
                "reason": "candidate_not_found",
                "rel": rel,
                "slider_path": slider_path,
                "rest_start": rest_start,
                "candidate": candidate,
            }
    except Exception as e:
        if debug:
            return {"reason": "exception", "error": str(e)}
        pass
    return None


def _convert_obj_to_pac_bytes(obj_path: str, original_pac_path: str) -> bytes:
    from .mesh_io import UnifiedMeshIO
    from .pac_builder import build_pac, parse_pac

    with open(original_pac_path, "rb") as f:
        original_data = f.read()

    original_mesh = parse_pac(original_data, original_pac_path)

    obj_data = UnifiedMeshIO.load_mesh_as_numpy(obj_path)

    from .pac_builder import SubMesh
    working_mesh = type(original_mesh)(
        path=original_pac_path,
        format="pac",
        submeshes=[],
        total_vertices=0,
        total_faces=0,
        has_uvs=False,
        has_bones=False,
        bbox_min=original_mesh.bbox_min,
        bbox_max=original_mesh.bbox_max,
    )

    obj_parts_by_name = {p["name"]: p for p in obj_data.get("parts", [])}

    # Import sanitize function to match OBJ export naming
    from .obj_exporter import _sanitize_obj_name

    for orig_sm in original_mesh.submeshes:
        # OBJ export uses _sanitize_obj_name() for object names, so match with sanitized name
        sanitized_name = _sanitize_obj_name(orig_sm.name)
        part = obj_parts_by_name.get(orig_sm.name) or obj_parts_by_name.get(sanitized_name)
        if part is None:
            verts = orig_sm.vertices
            uvs = orig_sm.uvs
            normals = orig_sm.normals
            faces = orig_sm.faces
            bone_indices = orig_sm.bone_indices
            bone_weights = orig_sm.bone_weights
        else:
            verts = [tuple(v) for v in part["verts"].tolist()]
            uvs = [tuple(u) for u in part["uvs"].tolist()] if part.get("uvs") is not None else orig_sm.uvs
            normals = [tuple(n) for n in part["normals"].tolist()] if part.get("normals") is not None else orig_sm.normals
            faces = [tuple(f) for f in part.get("faces", orig_sm.faces).tolist()] if part.get("faces") is not None else orig_sm.faces
            bone_indices = orig_sm.bone_indices
            bone_weights = orig_sm.bone_weights

        sm = SubMesh(
            name=orig_sm.name,
            material=orig_sm.material,
            texture=orig_sm.texture,
            vertices=verts,
            uvs=uvs,
            faces=faces,
            normals=normals,
            bone_indices=bone_indices,
            bone_weights=bone_weights,
            source_vertex_map=list(range(len(verts))),
            vertex_count=len(verts),
            face_count=len(faces),
            source_vertex_offsets=orig_sm.source_vertex_offsets,
            source_vertex_stride=orig_sm.source_vertex_stride,
            source_index_offset=orig_sm.source_index_offset,
            source_descriptor_offset=orig_sm.source_descriptor_offset,
            source_lod_count=orig_sm.source_lod_count,
            source_bbox_min=orig_sm.source_bbox_min,
            source_bbox_extent=orig_sm.source_bbox_extent,
        )
        working_mesh.submeshes.append(sm)

    working_mesh.total_vertices = sum(len(sm.vertices) for sm in working_mesh.submeshes)
    working_mesh.total_faces = sum(len(sm.faces) for sm in working_mesh.submeshes)
    working_mesh.has_uvs = any(sm.uvs for sm in working_mesh.submeshes)

    pac_bytes = build_pac(working_mesh, original_data)
    return pac_bytes


def _convert_task(
    obj_path: str,
    pac_rel: str,
    original_pac: str,
    temp_dir: str,
) -> Tuple[str, str]:
    tmp_path = os.path.join(temp_dir, pac_rel.replace("/", "_"))
    try:
        if original_pac:
            data = _convert_obj_to_pac_bytes(obj_path, original_pac)
        else:
            with open(obj_path, "rb") as f:
                data = f.read()
        with open(tmp_path, "wb") as f:
            f.write(data)
        return (pac_rel, tmp_path)
    except Exception:
        with open(obj_path, "rb") as fin:
            with open(tmp_path, "wb") as fout:
                shutil.copyfileobj(fin, fout, length=1 * 1024 * 1024)
        fallback_rel = pac_rel if pac_rel.endswith(".pac") else pac_rel.rsplit(".", 1)[0] + ".pac"
        return (fallback_rel, tmp_path)


def _replace_obj_with_pac_in_index(data):
    if isinstance(data, dict):
        return {k: _replace_obj_with_pac_in_index(v) for k, v in data.items()}
    if isinstance(data, list):
        return [_replace_obj_with_pac_in_index(item) for item in data]
    if isinstance(data, str) and data.lower().endswith(".obj"):
        return data.rsplit(".", 1)[0] + ".pac"
    return data


def export_character_and_outfits_pack(
    character_id: str,
    resource_dir: str,
    max_workers: int = 0,
    progress_callback=None,
    output_zip_path: Optional[str] = None,
) -> str:
    original_body_dir = os.path.join(resource_dir, "original_body")
    target_body_dir = os.path.join(resource_dir, "target_body")
    char_config_dir = os.path.join(resource_dir, "char_config")
    exported_outfit_dir = os.path.join(resource_dir, "exported_outfit")
    original_outfit_dir = os.path.join(resource_dir, "original_outfit")

    cfg_path = os.path.join(char_config_dir, f"{character_id}.json")
    if not os.path.isfile(cfg_path):
        raise CharacterPackError(
            f"Character config not found: {cfg_path}. "
            f"Cannot export pack for character_id '{character_id}'."
        )

    # Use user-specified path, or fall back to default location
    if output_zip_path:
        zip_path = os.path.abspath(output_zip_path)
        # Ensure directory exists
        os.makedirs(os.path.dirname(zip_path), exist_ok=True)
    else:
        exported_pack_dir = os.path.join(resource_dir, "exported_pack")
        os.makedirs(exported_pack_dir, exist_ok=True)
        zip_path = os.path.join(
            exported_pack_dir,
            f"Character_and_Outfits_{character_id}.zip"
        )

    version = get_version()

    if max_workers <= 0:
        cpu_count = os.cpu_count() or 1
        max_workers = max(1, min(4, cpu_count))
    else:
        max_workers = max(1, min(max_workers, 8))

    CONV_MAX = 60
    ZIP_MIN = 60
    ZIP_MAX = 100

    def report(current: int, total: int):
        if progress_callback is None:
            return
        try:
            progress_callback(current, total)
        except Exception:
            pass

    # Step 1: collect tasks
    # Only collect files for the activated character_id
    obj_tasks: List[Tuple[str, str, str, str]] = []
    other_file_tasks: List[Tuple[str, str]] = []

    char_exported_outfit_dir = os.path.join(exported_outfit_dir, character_id)
    if os.path.isdir(char_exported_outfit_dir):
        for root, _, filenames in os.walk(char_exported_outfit_dir):
            for fn in filenames:
                src_full = os.path.join(root, fn)
                rel = os.path.relpath(src_full, resource_dir)
                rel = rel.replace("\\", "/")

                if fn.lower().endswith(".obj"):
                    pac_rel = rel.rsplit(".", 1)[0] + ".pac"
                    original_pac = _find_original_pac_for_obj(
                        src_full,
                        exported_outfit_dir,
                        original_outfit_dir,
                        target_body_dir=target_body_dir,
                    )
                    debug_info = ""
                    if not original_pac:
                        dbg = _find_original_pac_for_obj(
                            src_full,
                            exported_outfit_dir,
                            original_outfit_dir,
                            target_body_dir=target_body_dir,
                            debug=True,
                        )
                        if isinstance(dbg, dict):
                            debug_info = " | debug: " + json.dumps(dbg, ensure_ascii=False)
                        original_pac = original_pac or ""
                    obj_tasks.append((src_full, pac_rel, original_pac, debug_info))
                else:
                    other_file_tasks.append((src_full, rel))

    # Step 2: parallel OBJ->PAC conversion
    total_obj = len(obj_tasks)

    TEMP_DIR_PREFIX = "outfitter_pack_"
    temp_root = tempfile.gettempdir()

    try:
        now = time.time()
        for entry in os.listdir(temp_root):
            candidate = os.path.join(temp_root, entry)
            if (
                os.path.isdir(candidate)
                and entry.startswith(TEMP_DIR_PREFIX)
                and (now - os.path.getmtime(candidate)) > 60
            ):
                try:
                    shutil.rmtree(candidate, ignore_errors=True)
                except Exception:
                    pass
    except Exception:
        pass

    temp_dir = tempfile.mkdtemp(prefix=TEMP_DIR_PREFIX)
    converted_paths: Dict[str, str] = {}

    task_args = [
        (src_full, pac_rel, original_pac, temp_dir)
        for (src_full, pac_rel, original_pac, debug_info) in obj_tasks
    ]

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_convert_task, *args): idx
            for idx, args in enumerate(task_args)
        }
        completed_convert = 0
        for fut in as_completed(futures):
            arcname, tmp_path = fut.result()
            converted_paths[arcname] = tmp_path

            completed_convert += 1
            c = completed_convert
            if total_obj > 0:
                progress = int(c * CONV_MAX / total_obj)
                report(progress, CONV_MAX)

    if total_obj > 0:
        report(CONV_MAX, CONV_MAX)
    else:
        report(ZIP_MIN, ZIP_MAX)

    # Step 3: prepare staging directory
    # Only collect files for the activated character_id
    staging_dir = os.path.join(temp_dir, "staging")
    os.makedirs(staging_dir, exist_ok=True)

    entries: List[str] = []
    file_entries: List[Tuple[str, str]] = []

    def add_staging(src_full: str, arcname: str):
        entries.append(arcname)
        dest = os.path.join(staging_dir, arcname)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(src_full, dest)
        file_entries.append((dest, arcname))

    # 1) char_config - only the activated character's config
    cfg_rel = f"char_config/{character_id}.json"
    add_staging(cfg_path, cfg_rel)

    # 2) original_mesh - only the activated character's original body
    char_original_body_dir = os.path.join(original_body_dir, character_id)
    if os.path.isdir(char_original_body_dir):
        for root, _, filenames in os.walk(char_original_body_dir):
            for fn in filenames:
                src_full = os.path.join(root, fn)
                rel_inside = os.path.relpath(src_full, char_original_body_dir).replace("\\", "/")
                mesh_rel = f"original_mesh/{character_id}/{rel_inside}"
                add_staging(src_full, mesh_rel)

    # 3) target_mesh - only the activated character's target body
    char_target_body_dir = os.path.join(target_body_dir, character_id)
    if os.path.isdir(char_target_body_dir):
        for root, _, filenames in os.walk(char_target_body_dir):
            for fn in filenames:
                src_full = os.path.join(root, fn)
                rel_inside = os.path.relpath(src_full, char_target_body_dir).replace("\\", "/")
                mesh_rel = f"target_mesh/{character_id}/{rel_inside}"
                add_staging(src_full, mesh_rel)

    # 3.5) outfit_config - only the activated character's outfit config file
    #     Convert .obj paths to .pac within the JSON before staging
    char_outfit_config_file = os.path.join(resource_dir, "outfit_config", f"{character_id}.json")
    if os.path.isfile(char_outfit_config_file):
        try:
            with open(char_outfit_config_file, "r", encoding="utf-8") as f:
                config_data = json.load(f)
            # Convert .obj -> .pac in all path fields (recursive)
            config_data = _replace_obj_with_pac_in_index(config_data)
            config_dest = os.path.join(
                staging_dir, "outfit_config", f"{character_id}.json"
            )
            os.makedirs(os.path.dirname(config_dest), exist_ok=True)
            with open(config_dest, "w", encoding="utf-8") as f:
                json.dump(config_data, f, indent=4, ensure_ascii=False)
            entries.append(f"outfit_config/{character_id}.json")
            file_entries.append((config_dest, f"outfit_config/{character_id}.json"))
        except Exception:
            # Fallback: direct copy if JSON processing fails
            add_staging(char_outfit_config_file, f"outfit_config/{character_id}.json")

    # 4) original_outfit - only completed outfit files for the activated character
    #    Read outfit_index.json's "outfits" values (exported_outfit paths) and derive
    #    the corresponding original_outfit paths by reversing the path structure.
    #
    #    exported_outfit path format:
    #      "exported_outfit/{char_id}/{target_body_path}/{mod_path}.{ext}"
    #
    #    Corresponding original_outfit path:
    #      "original_outfit/{char_id}/{mod_path}.{ext}"
    outfit_index_path = os.path.join(exported_outfit_dir, character_id, "outfit_index.json")
    if os.path.isfile(outfit_index_path):
        try:
            with open(outfit_index_path, "r", encoding="utf-8-sig") as f:
                index_data = json.load(f)
            outfits_map = index_data.get("outfits", {})
            if isinstance(outfits_map, dict):
                char_outfit_dir = os.path.join(original_outfit_dir, character_id)
                added_outfit_arcnames: set = set()
                
                # Iterate through values (exported_outfit file paths) to derive original_outfit paths
                for mod_path_key, exported_paths in outfits_map.items():
                    if not isinstance(exported_paths, list):
                        continue
                    
                    for exported_path in exported_paths:
                        normalized_path = exported_path.replace("\\", "/")
                        prefix = f"exported_outfit/{character_id}/"
                        if not normalized_path.startswith(prefix):
                            continue
                        
                        remainder = normalized_path[len(prefix):]
                        first_slash = remainder.find("/")
                        if first_slash < 0:
                            continue
                        
                        mod_path_with_ext = remainder[first_slash + 1:]
                        path_without_ext, exported_ext = os.path.splitext(mod_path_with_ext)
                        
                        # Try to find the file in original_outfit/{char_id}/
                        src_full = None
                        actual_rel_path = None
                        for try_ext in [exported_ext, ".pac", ".obj"]:
                            if not try_ext:
                                continue
                            candidate_rel = path_without_ext + try_ext
                            candidate_full = os.path.join(char_outfit_dir, candidate_rel)
                            if os.path.isfile(candidate_full):
                                src_full = candidate_full
                                actual_rel_path = candidate_rel
                                break
                        
                        if src_full is None or actual_rel_path is None:
                            continue
                        
                        arcname = f"original_outfit/{character_id}/{actual_rel_path}"
                        if arcname in added_outfit_arcnames:
                            continue
                        added_outfit_arcnames.add(arcname)
                        add_staging(src_full, arcname)
        except Exception:
            pass

    # 5) exported_outfit (converted PACs + other files)
    for arcname, tmp_path in converted_paths.items():
        zip_arcname = arcname.replace("exported_outfit/", "exported_outfit/", 1)
        dest = os.path.join(staging_dir, zip_arcname)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(tmp_path, dest)
        entries.append(zip_arcname)
        file_entries.append((dest, zip_arcname))

    for src_full, rel in other_file_tasks:
        if rel.startswith("exported_outfit/"):
            # 对于 outfit_index.json，需要将索引中的 .obj 路径替换为 .pac
            # 以确保压缩包内的索引与压缩包内的实际文件（.pac）匹配
            if rel.lower().endswith("outfit_index.json"):
                try:
                    with open(src_full, "r", encoding="utf-8-sig") as f:
                        index_data = json.load(f)
                    # 只转换 outftis 中的导出文件路径（.obj -> .pac）
                    # 不转换 target_body_folders（与 outfit 无关）
                    if "outfits" in index_data and isinstance(index_data["outfits"], dict):
                        new_outfits = {}
                        for orig_key, exported_paths in index_data["outfits"].items():
                            if isinstance(exported_paths, list):
                                new_paths = []
                                for ep in exported_paths:
                                    if isinstance(ep, str) and ep.lower().endswith(".obj"):
                                        new_paths.append(ep.rsplit(".", 1)[0] + ".pac")
                                    else:
                                        new_paths.append(ep)
                                new_outfits[orig_key] = new_paths
                            else:
                                new_outfits[orig_key] = exported_paths
                        index_data["outfits"] = new_outfits
                    dest = os.path.join(staging_dir, rel)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with open(dest, "w", encoding="utf-8-sig") as f:
                        json.dump(index_data, f, ensure_ascii=False, indent=2)
                    entries.append(rel)
                    file_entries.append((dest, rel))
                except Exception:
                    # 转换失败时回退为直接复制
                    add_staging(src_full, rel)
            else:
                add_staging(src_full, rel)

    # 6) pack_info.json
    pack_info = {
        "outfitter_version": version,
        "character_ids": [character_id],
        "entries": list(entries),
    }
    pack_info_file = os.path.join(staging_dir, "pack_info.json")
    with open(pack_info_file, "w", encoding="utf-8") as f:
        json.dump(pack_info, f, indent=2, ensure_ascii=False)
    entries.append("pack_info.json")
    file_entries.append((pack_info_file, "pack_info.json"))

    # Step 4: create ZIP
    if os.path.exists(zip_path):
        os.remove(zip_path)

    def zip_progress(current: int, total: int, arcname: str = ""):
        progress = int(ZIP_MIN + (current / max(total, 1)) * (ZIP_MAX - ZIP_MIN))
        report(progress, ZIP_MAX)

    create_zip(
        output_path=zip_path,
        file_list=file_entries,
        progress_callback=zip_progress,
        use_zstd=True,
        zstd_level=9,
    )

    # Cleanup temp dir
    try:
        shutil.rmtree(temp_dir, ignore_errors=True)
    except Exception:
        pass

    return os.path.abspath(zip_path)