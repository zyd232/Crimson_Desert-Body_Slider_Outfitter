import os
from pathlib import Path
from typing import Tuple, Optional, List
import numpy as np
from .pac_builder import parse_pac, build_pac, ParsedMesh
from .obj_exporter import export_mesh_data_to_obj


def _as_mesh_array(seq, width: int, dtype=np.float32):
    """Convert a list of per-element tuples into a 2-D array of the given width.

    Empty input yields a properly shaped (0, width) array instead of the 1-D
    empty array numpy produces for an empty list. Some third-party PAC files
    contain degenerate submeshes that declare vertices but zero triangles
    (e.g. the "noshadow" placeholders left behind after a shadow mesh was
    stripped), which results in an empty vertex list. A 1-D empty array makes
    every downstream consumer (scipy cKDTree, trimesh, np.concatenate) raise,
    so the shape is normalized here, once, at the container boundary.
    """
    if not seq:
        return np.zeros((0, width), dtype=dtype)
    return np.asarray(seq, dtype=dtype).reshape(-1, width)


class UnifiedMeshIO:

    @staticmethod
    def load_mesh_as_numpy(file_path: str) -> dict:
        """
        Load mesh into a unified container:
        {
          "format": str,
          "parsed_obj": ParsedMesh or None,
          "original_data": bytes or None,
          "parts": [
            {
              "name": str,
              "verts": np.ndarray,
              "normals": np.ndarray or None,
              "uvs": np.ndarray or None,
              "mat_name": str
            }
          ]
        }
        """
        path = Path(file_path)
        ext = path.suffix.lower()
        container = {
            "format": ext.strip("."),
            "parsed_obj": None,
            "original_data": None,
            "parts": []
        }

        if ext == ".pac":
            with open(path, "rb") as f:
                raw_bytes = f.read()
            parsed_pac: ParsedMesh = parse_pac(raw_bytes, str(path))
            container["parsed_obj"] = parsed_pac
            container["original_data"] = raw_bytes

            for sm in parsed_pac.submeshes:
                container["parts"].append({
                    "name": sm.name,
                    "verts": _as_mesh_array(sm.vertices, 3),
                    "normals": _as_mesh_array(sm.normals, 3) if sm.normals else None,
                    "uvs": _as_mesh_array(sm.uvs, 2) if sm.uvs else None,
                    "faces": _as_mesh_array(sm.faces, 3, dtype=np.int32) if sm.faces else None,
                    "mat_name": sm.material
                })

        elif ext == ".obj":
            # Parse OBJ with multi-object support (respecting 'o' object headers)
            # Each object becomes a separate part with its own name
            global_vertices = []
            global_vn_list = []
            global_uvs = []
            # objects: {name: {"vert_start": int, "faces": [], "mat_name": str}}
            objects = {}
            current_object = None
            current_mat = "default_material"

            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    t = line.strip().split()
                    if not t:
                        continue
                    if t[0] == "o":
                        # New object header
                        current_object = t[1]
                        current_mat = "default_material"
                        if current_object not in objects:
                            objects[current_object] = {
                                "vert_start": len(global_vertices),
                                "faces": [],
                                "mat_name": current_mat,
                            }
                    elif t[0] == "usemtl":
                        if len(t) >= 2:
                            current_mat = t[1]
                            if current_object and current_object in objects:
                                objects[current_object]["mat_name"] = current_mat
                    elif t[0] == "v":
                        global_vertices.append([float(t[1]), float(t[2]), float(t[3])])
                    elif t[0] == "vn":
                        global_vn_list.append([float(t[1]), float(t[2]), float(t[3])])
                    elif t[0] == "vt":
                        global_uvs.append([float(t[1]), float(t[2])])
                    elif t[0] == "f":
                        face = []
                        for x in t[1:4]:
                            xp = x.split("/")
                            v_idx = int(xp[0]) - 1
                            face.append(v_idx)
                        if current_object and current_object in objects:
                            objects[current_object]["faces"].append(face)
                        else:
                            # No object header yet: create a default object
                            if "__default__" not in objects:
                                objects["__default__"] = {
                                    "vert_start": 0,
                                    "faces": [],
                                    "mat_name": "default_material",
                                }
                            objects["__default__"]["faces"].append(face)

            # If no objects found (empty file), skip
            if not objects:
                return container

            # Build parts per object
            # First, compute per-vertex normals for the entire mesh
            v_to_vn = {}
            # Re-scan to extract vn mapping from faces (need to re-read or store during parse)
            # Instead, build normals from global_vn_list using the same logic as before
            # We need to re-parse faces to get vn mapping. Store it during the parse above.
            # Simplification: compute smooth normals from vertices + faces per object

            # Build vertex-to-normal mapping by re-reading the file for vn references
            # (more reliable than trying to track it in the first pass)
            face_vn_map = {}  # {v_idx: vn_idx}
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    t = line.strip().split()
                    if not t or t[0] != "f":
                        continue
                    for x in t[1:4]:
                        xp = x.split("/")
                        v_idx = int(xp[0]) - 1
                        vn_idx = (int(xp[2]) - 1) if len(xp) >= 3 and xp[2] else None
                        if vn_idx is not None and v_idx not in face_vn_map:
                            face_vn_map[v_idx] = vn_idx

            for obj_name, obj_data in objects.items():
                vert_start = obj_data["vert_start"]
                # Determine vert_end: next object's vert_start, or end of global
                next_name = None
                obj_keys = list(objects.keys())
                obj_idx = obj_keys.index(obj_name)
                if obj_idx + 1 < len(obj_keys):
                    vert_end = objects[obj_keys[obj_idx + 1]]["vert_start"]
                else:
                    vert_end = len(global_vertices)

                obj_verts = global_vertices[vert_start:vert_end]
                obj_faces_local = []
                for face in obj_data["faces"]:
                    # Convert global indices to local indices
                    local_face = []
                    for v_idx in face:
                        if vert_start <= v_idx < vert_end:
                            local_face.append(v_idx - vert_start)
                        else:
                            local_face.append(v_idx)
                    obj_faces_local.append(local_face)

                # Build normals for this object's vertices
                obj_normals = []
                for i_local in range(len(obj_verts)):
                    i_global = vert_start + i_local
                    if i_global in face_vn_map and global_vn_list:
                        vn_idx = face_vn_map[i_global]
                        if 0 <= vn_idx < len(global_vn_list):
                            obj_normals.append(global_vn_list[vn_idx])
                        else:
                            obj_normals.append([0.0, 1.0, 0.0])
                    else:
                        obj_normals.append([0.0, 1.0, 0.0])

                # Extract UVs for this object
                # UVs are stored globally but we need to figure out which belong to this object
                # Since v, vt, vn are 1:1 in our export format, UV range matches vertex range
                obj_uvs = global_uvs[vert_start:vert_end] if len(global_uvs) >= vert_end else []

                # Use the object name (sanitize __default__ to path.stem)
                part_name = path.stem if obj_name == "__default__" else obj_name

                container["parts"].append({
                    "name": part_name,
                    "verts": np.array(obj_verts, dtype=np.float32),
                    "normals": np.array(obj_normals, dtype=np.float32) if obj_normals else None,
                    "uvs": np.array(obj_uvs, dtype=np.float32) if obj_uvs else None,
                    "faces": np.array(obj_faces_local, dtype=np.int32) if obj_faces_local else None,
                    "mat_name": obj_data.get("mat_name", "default_material")
                })

        return container

    @staticmethod
    def load_preview_mesh(file_path: str) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """
        Load mesh for 3D preview (vertices + faces only).
        For multi-submesh files, this returns the first submesh only.
        For full multi-submesh preview, use load_preview_meshes instead.
        """
        meshes = UnifiedMeshIO.load_preview_meshes(file_path)
        if not meshes:
            return None, None
        return meshes[0]

    @staticmethod
    def load_preview_meshes(file_path: str) -> List[Tuple[np.ndarray, np.ndarray]]:
        """
        Load all submeshes for 3D preview.
        Returns list of (verts, faces) for each submesh.
        - .obj: single submesh.
        - .pac: one (verts, faces) per submesh.
        """
        if not file_path or not os.path.exists(file_path):
            return []

        ext = Path(file_path).suffix.lower()
        result = []

        if ext == ".pac":
            with open(file_path, "rb") as f:
                raw_bytes = f.read()
            parsed_pac: ParsedMesh = parse_pac(raw_bytes, str(file_path))

            for sm in parsed_pac.submeshes:
                verts = np.array(sm.vertices, dtype=np.float32)
                faces = np.array(sm.faces, dtype=np.int32) if sm.faces else None
                if faces is None or faces.size == 0:
                    # Fallback: treat vertex stream as triangles
                    if len(verts) % 3 == 0:
                        faces = np.arange(len(verts), dtype=np.int32)
                    else:
                        continue
                result.append((verts, faces))

        elif ext == ".obj":
            container = UnifiedMeshIO.load_mesh_as_numpy(file_path)
            parts = container.get("parts", [])
            if not parts:
                return []

            # Each part now has its own faces (multi-object support)
            for part in parts:
                verts = part.get("verts")
                faces = part.get("faces")
                if verts is None or len(verts) == 0:
                    continue
                if faces is None or len(faces) == 0:
                    continue
                result.append((np.array(verts, dtype=np.float32), np.array(faces, dtype=np.int32)))

        return result

    @staticmethod
    def save_numpy_to_mesh(file_container: dict, output_path: str):
        """
        Save mesh container to file, respecting its original format.
        For 'pac', rebuilds PAC; for 'obj', exports OBJ.
        """
        fmt = file_container["format"]
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        if fmt == "pac":
            parsed_pac: ParsedMesh = file_container["parsed_obj"]
            original_data = file_container["original_data"]
            for i, part in enumerate(file_container["parts"]):
                parsed_pac.submeshes[i].vertices = [tuple(v) for v in part["verts"].tolist()]
                if part["normals"] is not None:
                    parsed_pac.submeshes[i].normals = [tuple(n) for n in part["normals"].tolist()]
            with open(path, "wb") as f:
                f.write(build_pac(parsed_pac, original_data))

        elif fmt == "obj":
            UnifiedMeshIO.save_as_obj(file_container, str(path))

    @staticmethod
    def save_as_obj(file_container: dict, output_path: str):
        """
        Export mesh container as OBJ, regardless of its original format.
        Used when we want to force OBJ output (e.g., exported_outfit).
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        parts = file_container.get("parts", [])
        if not parts:
            path.write_text("# No meshes to export\n", encoding="utf-8")
            return

        morphed, mat, uvs, norms = {}, {}, {}, {}

        for part in parts:
            name = part["name"]
            verts = part["verts"]
            part_faces = part.get("faces")

            # Each part should have its own faces now
            if part_faces is not None:
                faces = np.array(part_faces, dtype=np.int32)
            else:
                # No faces available; skip this part
                continue

            if len(verts) == 0 or len(faces) == 0:
                continue

            morphed[name] = {"vertices": verts, "faces": faces}
            mat[name] = part.get("mat_name", "default_material")
            if part.get("uvs") is not None:
                uvs[name] = part["uvs"]
            if part.get("normals") is not None:
                norms[name] = part["normals"]

        export_mesh_data_to_obj(morphed, mat, uvs, norms, str(path))
