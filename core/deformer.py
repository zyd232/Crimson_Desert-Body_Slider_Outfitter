import logging
import numpy as np
from scipy.spatial import cKDTree

logger = logging.getLogger(__name__)


def batch_fit_multi_part_clothing(
    base_body_verts,
    morphed_body_verts,
    parts_list,
    fit_threshold=0.12,
    push_offset=0.0002,
    morphed_body_normals=None,
    base_body_normals=None,
):
    """
    原始 IDW 算法入口（保持基础向后兼容性）
    """
    logger.info(f"Starting Base IDW batch fitting. Parts count: {len(parts_list)}")
    base_tree = cKDTree(base_body_verts)

    results = []
    for part in parts_list:
        cloth_verts = part.get("verts", part.get("vertices"))
        cloth_normals = part.get("normals", None)

        # Degenerate submesh (declared vertices but no triangles, e.g. a
        # "noshadow" placeholder in some third-party PAC files): nothing to
        # deform, but still emit one result per part so that the caller's
        # index-based write-back stays aligned.
        if cloth_verts is None or len(cloth_verts) == 0:
            results.append({
                "deformed_verts": np.zeros((0, 3), dtype=np.float32),
                "deformed_normals": None,
            })
            continue

        dists, indices = base_tree.query(cloth_verts, k=1, workers=-1)
        displacements = morphed_body_verts - base_body_verts
        deformed_verts = cloth_verts + displacements[indices]

        final_verts = deformed_verts.copy()
        if cloth_normals is not None:
            final_verts += cloth_normals * push_offset

        results.append({
            "deformed_verts": final_verts,
            "deformed_normals": cloth_normals
        })
    return results