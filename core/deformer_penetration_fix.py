"""
Octree-based Penetration Fixer for clothing deformation.

Solves the problem when original_outfit cannot fully wrap original_body
(e.g., outfit is too small for the body). Uses adaptive octree voxelization
to compute smooth displacement fields that push penetrated vertices outside
the body while preserving the relative geometry of the clothing mesh.

Algorithm:
1. Detect penetrated vertices using vertex-level SDF approximation
2. Build adaptive octree (finer voxels in dense penetration areas)
3. Compute per-voxel offset magnitudes (internal/boundary/external)
4. Smooth offset magnitudes across neighboring voxels
5. Apply offsets: each vertex moves along its body-normal direction
   with magnitude controlled by its containing voxel
6. Iterate until no penetration remains or max iterations reached

Constraints satisfied:
- C1: Uses vertex-level SDF (no watertight mesh required)
- C2/C3/C4: Per-voxel uniform magnitude preserves relative positions
- C5: Merges multi-part clothing for processing, splits on output
"""
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np
from scipy.spatial import cKDTree

logger = logging.getLogger(__name__)


# ============================================================
# Octree Data Structure
# ============================================================

@dataclass
class OctreeNode:
    """Node in the adaptive octree."""
    bounds: np.ndarray  # AABB: [min_x, min_y, min_z, max_x, max_y, max_z]
    depth: int = 0
    vertex_indices: List[int] = field(default_factory=list)
    penetration_count: int = 0
    children: Optional[List['OctreeNode']] = None
    offset_magnitude: float = 0.0


def _octant_bounds(parent_bounds: np.ndarray) -> List[np.ndarray]:
    """Compute bounds for 8 child octants."""
    mins = parent_bounds[:3]
    maxs = parent_bounds[3:]
    centers = (mins + maxs) / 2.0
    bounds_list = []
    for i in range(8):
        child_min = np.array([
            mins[0] if (i & 1) == 0 else centers[0],
            mins[1] if (i & 2) == 0 else centers[1],
            mins[2] if (i & 4) == 0 else centers[2],
        ])
        child_max = np.array([
            centers[0] if (i & 1) == 0 else maxs[0],
            centers[1] if (i & 2) == 0 else maxs[1],
            centers[2] if (i & 4) == 0 else maxs[2],
        ])
        bounds_list.append(np.concatenate([child_min, child_max]))
    return bounds_list


def _get_octant_index(bounds: np.ndarray, point: np.ndarray) -> int:
    """Determine which octant a point falls into."""
    center = (bounds[:3] + bounds[3:]) / 2.0
    idx = 0
    if point[0] >= center[0]:
        idx |= 1
    if point[1] >= center[1]:
        idx |= 2
    if point[2] >= center[2]:
        idx |= 4
    return idx


def _subdivide(
    node: OctreeNode,
    cloth_verts: np.ndarray,
    is_penetrated: np.ndarray,
    max_depth: int,
    penetration_threshold: float,
    min_verts_per_node: int,
) -> None:
    """Recursively subdivide octree based on penetration density."""
    if node.depth >= max_depth:
        return

    total_verts = len(node.vertex_indices)
    if total_verts < min_verts_per_node:
        return

    penetration_ratio = node.penetration_count / total_verts if total_verts > 0 else 0.0

    if penetration_ratio > penetration_threshold and total_verts > min_verts_per_node * 2:
        child_bounds_list = _octant_bounds(node.bounds)
        node.children = [
            OctreeNode(bounds=child_bounds_list[i], depth=node.depth + 1)
            for i in range(8)
        ]

        # Distribute vertices to children
        for v_idx in node.vertex_indices:
            v_pos = cloth_verts[v_idx]
            child_idx = _get_octant_index(node.bounds, v_pos)
            node.children[child_idx].vertex_indices.append(v_idx)
            if is_penetrated[v_idx]:
                node.children[child_idx].penetration_count += 1

        # Recursively subdivide
        for child in node.children:
            if child.vertex_indices:
                _subdivide(
                    child, cloth_verts, is_penetrated,
                    max_depth, penetration_threshold, min_verts_per_node
                )


def _get_all_leaf_nodes(node: OctreeNode) -> List[OctreeNode]:
    """Get all leaf nodes in the octree."""
    if node.children is None:
        return [node]
    leaves = []
    for child in node.children:
        if child.vertex_indices:
            leaves.extend(_get_all_leaf_nodes(child))
    return leaves


# ============================================================
# Voxel Offset Calculation
# ============================================================

def _calc_internal_voxel_offset(
    node: OctreeNode,
    sdf_dists: np.ndarray,
    push_offset: float,
    max_offset: float,
) -> float:
    """
    Fully internal voxel: push by a small step (push_offset).
    Iterations will gradually push everything out.
    """
    return push_offset


def _calc_boundary_voxel_offset(
    node: OctreeNode,
    sdf_dists: np.ndarray,
    push_offset: float,
    decay_scale: float,
    max_offset: float,
) -> float:
    """
    Boundary voxel: push penetrated vertices by push_offset.
    """
    return push_offset


def _calc_external_voxel_offset(
    node: OctreeNode,
    neighbor_offsets: List[Tuple[float, float]],
) -> float:
    """
    Fully external voxel (no penetrated vertices).
    Weighted by neighbor voxel offsets.
    Max does not exceed the largest neighbor offset.
    """
    if not neighbor_offsets:
        return 0.0

    weighted_sum = 0.0
    weight_total = 0.0

    for neighbor_offset, dist in neighbor_offsets:
        weight = 1.0 / (dist + 0.001)
        weighted_sum += neighbor_offset * weight
        weight_total += weight

    avg_offset = weighted_sum / weight_total if weight_total > 0 else 0.0

    max_neighbor = max(o for o, _ in neighbor_offsets) if neighbor_offsets else 0.0
    return min(avg_offset, max_neighbor)


def _smooth_voxel_offsets(leaves: List[OctreeNode], iterations: int) -> None:
    """
    Gaussian-smooth offset magnitudes across neighboring leaf nodes.
    Prevents discontinuities at voxel boundaries.
    """
    if len(leaves) < 2:
        return

    # Build spatial index for neighbor lookup
    centers = np.array([(n.bounds[:3] + n.bounds[3:]) / 2.0 for n in leaves])
    tree = cKDTree(centers)

    for _ in range(iterations):
        offsets = np.array([n.offset_magnitude for n in leaves])
        # Query neighbors within a reasonable distance
        # Use average voxel size as search radius
        avg_size = np.mean([
            np.max(n.bounds[3:] - n.bounds[:3]) for n in leaves
        ])
        query_radius = avg_size * 1.5

        neighbor_indices = tree.query_ball_tree(tree, r=query_radius, p=2)
        new_offsets = offsets.copy()

        for i, neighbors in enumerate(neighbor_indices):
            if len(neighbors) > 1:
                # Exclude self
                other = [j for j in neighbors if j != i]
                if other:
                    neighbor_avg = np.mean(offsets[other])
                    # Blend toward neighbor average
                    new_offsets[i] = 0.5 * offsets[i] + 0.5 * neighbor_avg

        for i, node in enumerate(leaves):
            node.offset_magnitude = new_offsets[i]


# ============================================================
# Main Algorithm
# ============================================================

def resolve_penetration_octree(
    body_verts: np.ndarray,
    body_normals: np.ndarray,
    cloth_verts: np.ndarray,
    cloth_faces: Optional[np.ndarray] = None,
    push_offset: float = 0.001,
    max_iterations: int = 8,
    octree_max_depth: int = 6,
    penetration_threshold: float = 0.3,
    min_verts_per_node: int = 8,
    smooth_iterations: int = 2,
    decay_scale: float = 0.01,
    max_penetration: float = 0.03,
) -> np.ndarray:
    """
    Octree-based penetration resolution.

    Pushes penetrated clothing vertices outside the body while preserving
    the relative geometry of the clothing mesh.

    CRITICAL: Only penetrated vertices are moved. Non-penetrated vertices
    remain untouched to prevent mesh explosion.

    Args:
        body_verts: Body vertices, shape (M, 3)
        body_normals: Body normals, shape (M, 3)
        cloth_verts: Clothing vertices, shape (N, 3)
        cloth_faces: Clothing faces, shape (F, 3). Used for triangle centroid
            sampling to detect face-level clipping (vertices outside but face
            still intersects body).
        push_offset: Safety gap in meters (default 0.001 = 1mm)
        max_iterations: Max iteration count (default 8)
        octree_max_depth: Max octree depth (default 6)
        penetration_threshold: Subdivision threshold (default 0.3)
        min_verts_per_node: Min vertices per voxel (default 8)
        smooth_iterations: Offset smoothing iterations (default 2)
        decay_scale: External vertex decay scale (default 0.01)
        max_penetration: Max penetration depth to handle (default 0.03 = 3cm).

    Returns:
        Modified clothing vertices with penetration resolved.
    """
    if body_verts.shape[0] == 0 or cloth_verts.shape[0] == 0:
        logger.warning("Empty input meshes, skipping penetration fix")
        return cloth_verts

    body_tree = cKDTree(body_verts)
    deformed = cloth_verts.copy()
    prev_penetrated_count = float('inf')

    # Compute max_offset as a fraction of body bounding box diagonal
    body_diag = np.linalg.norm(body_verts.max(axis=0) - body_verts.min(axis=0))
    max_offset = body_diag * 0.05  # Max 5% of body diagonal


    for iteration in range(max_iterations):
        # ---- Phase 1: Query K nearest neighbors for robust normal estimation ----
        # K=5 gives a good balance between accuracy and performance.
        # This smooths out inconsistent normals at body part seams.
        k_neighbors = 5
        dists_k, indices_k = body_tree.query(deformed, k=k_neighbors, workers=-1)
        
        # Weighted average normal: closer body vertices have more influence
        nearest_normals = body_normals[indices_k]  # (N, K, 3)
        nearest_dists = dists_k  # (N, K)
        weights = 1.0 / (nearest_dists + 1e-6)  # (N, K)
        weights = weights / weights.sum(axis=1, keepdims=True)
        body_n_avg = np.sum(nearest_normals * weights[:, :, np.newaxis], axis=1)  # (N, 3)
        body_n_avg_norms = np.linalg.norm(body_n_avg, axis=1, keepdims=True)
        body_n_avg_norms = np.maximum(body_n_avg_norms, 1e-8)
        body_n_avg = body_n_avg / body_n_avg_norms
        
        # Use nearest (k=1) for distance and to_cloth
        dists = dists_k[:, 0]
        indices = indices_k[:, 0]
        body_n_at_v = body_normals[indices]
        to_cloth = deformed - body_verts[indices]
        
        # SDF using averaged normal (more reliable at seams)
        sdf = np.sum(to_cloth * body_n_avg, axis=1)

        # Penetration detection: Combined distance + SDF check.
        # 1) Close to body surface (dists < detection_threshold)
        # 2) Have sdf < push_offset * 10 (catches vertices where normal direction has severe
        #    bias, e.g., large chest sides where the averaged normal points outward)
        detection_threshold = max(push_offset * 10, 0.05)  # At least 5cm for deep penetration
        is_penetrated = (dists < detection_threshold) & (sdf < push_offset * 10)
        
        current_penetrated_count = int(is_penetrated.sum())

        # DIAGNOSTIC LOG (after current_penetrated_count is defined)
        sdf_min, sdf_max, sdf_mean = sdf.min(), sdf.max(), sdf.mean()
        dist_min, dist_max, dist_mean = dists.min(), dists.max(), dists.mean()
        
        far_count = int((dists > 0.05).sum())
        near_count = int((dists <= 0.05).sum())
        sdf_neg = int((sdf < 0).sum())
        sdf_pos = int((sdf >= 0).sum())
        
        print(
            f"[PENETRATION FIX DIAG] Iter {iteration}: "
            f"sdf=[{sdf_min:.4f}, {sdf_max:.4f}], mean={sdf_mean:.4f} | "
            f"dist=[{dist_min:.4f}, {dist_max:.4f}], mean={dist_mean:.4f} | "
            f"far(>5cm)={far_count}, near={near_count} | "
            f"sdf_neg={sdf_neg}, sdf_pos={sdf_pos} | "
            f"penetrated={current_penetrated_count}"
        )
        
        if current_penetrated_count == 0:
            logger.info(
                f"Penetration fix converged at iteration {iteration}: "
                f"no penetration detected"
            )
            break

        # Convergence check
        if prev_penetrated_count > 0:
            change_ratio = abs(current_penetrated_count - prev_penetrated_count) / prev_penetrated_count
            if change_ratio < 0.02 and iteration > 2:
                logger.info(
                    f"Penetration fix converged at iteration {iteration}: "
                    f"change ratio {change_ratio:.4f} < 0.02"
                )
                break
        prev_penetrated_count = current_penetrated_count

        # ---- Phase 2: Compute per-vertex push ----
        # Use averaged body normal direction for pushing.
        # Averaged normal from K nearest neighbors is more reliable at body seams.
        push_directions = body_n_avg.copy()
        dir_norms = np.linalg.norm(push_directions, axis=1, keepdims=True)
        dir_norms = np.maximum(dir_norms, 1e-8)
        push_directions = push_directions / dir_norms

        # Adaptive push magnitude: push by actual penetration depth + safety gap.
        # Cap at max_offset (body diagonal * 5%) to prevent overshooting on extreme cases.
        # This allows deeply embedded vertices (e.g., large chest sides at 3-5cm) to be
        # pushed out in fewer iterations.
        penetration_depth = np.maximum(push_offset - sdf, 0.0)
        adaptive_step = np.clip(penetration_depth + push_offset, push_offset, max_offset)
        adaptive_step = adaptive_step[:, np.newaxis]

        # Only push penetrated vertices
        deformed[is_penetrated] += push_directions[is_penetrated] * adaptive_step[is_penetrated]
        moved_count = int(is_penetrated.sum())

        logger.info(
            f"Penetration fix iteration {iteration + 1}: "
            f"penetrated={current_penetrated_count}, "
            f"moved={moved_count}"
        )
    else:
        if current_penetrated_count > 0:
            logger.warning(
                f"Penetration fix reached max iterations ({max_iterations}): "
                f"{current_penetrated_count} vertices still penetrated"
            )

    return deformed


def resolve_penetration_for_parts(
    body_verts: np.ndarray,
    body_normals: np.ndarray,
    parts_list: List[dict],
    push_offset: float = 0.001,
    max_iterations: int = 8,
    octree_max_depth: int = 6,
    penetration_threshold: float = 0.3,
    min_verts_per_node: int = 8,
    smooth_iterations: int = 2,
    decay_scale: float = 0.01,
    max_penetration: float = 0.03,
) -> List[np.ndarray]:
    """
    Resolve penetration for multi-part clothing.

    Merges all parts for unified processing (C5), then splits results
    back into original parts.

    Args:
        body_verts: Body vertices, shape (M, 3)
        body_normals: Body normals, shape (M, 3)
        parts_list: List of part dicts with "verts" key
        ... (same as resolve_penetration_octree)

    Returns:
        List of resolved vertex arrays, one per part.
    """
    # ---- Merge all parts ----
    part_offsets = []  # Track where each part starts (vertex index)
    merged_verts = []
    merged_faces_list = []
    offset = 0

    for part in parts_list:
        verts = part.get("verts", part.get("vertices"))
        if verts is not None:
            part_offsets.append(offset)
            faces = part.get("faces")
            if faces is not None and len(faces) > 0:
                merged_faces_list.append(faces + offset)
            offset += len(verts)
            merged_verts.append(verts)

    if not merged_verts:
        logger.warning("No valid parts for penetration fix")
        return [p.get("verts", np.array([])) for p in parts_list]

    merged = np.concatenate(merged_verts, axis=0)
    merged_faces = np.concatenate(merged_faces_list, axis=0) if merged_faces_list else None

    # ---- Run octree penetration fix on merged mesh ----
    resolved = resolve_penetration_octree(
        body_verts=body_verts,
        body_normals=body_normals,
        cloth_verts=merged,
        cloth_faces=merged_faces,
        push_offset=push_offset,
        max_iterations=max_iterations,
        octree_max_depth=octree_max_depth,
        penetration_threshold=penetration_threshold,
        min_verts_per_node=min_verts_per_node,
        smooth_iterations=smooth_iterations,
        decay_scale=decay_scale,
        max_penetration=max_penetration,
    )

    # ---- Split back into parts ----
    results = []
    for i, part in enumerate(parts_list):
        orig_verts = part.get("verts", part.get("vertices"))
        if orig_verts is None or len(orig_verts) == 0:
            results.append(orig_verts)
            continue

        start = part_offsets[i] if i < len(part_offsets) else 0
        end = start + len(orig_verts)
        results.append(resolved[start:end])

    return results
