"""
Displacement Field-based Penetration Fixer for clothing deformation.

Solves the problem when original_outfit cannot fully wrap original_body
(e.g., outfit is too small for the body). Uses displacement field propagation
to push penetrated vertices outside the body while preserving the relative
geometry of the clothing mesh.

Algorithm:
1. Detect penetrated vertices using vertex-level SDF approximation
2. Compute displacement field (penetrated vertices get push amount)
3. Propagate displacement via mesh topology (within parts)
4. Propagate displacement via spatial proximity (across parts)
5. Apply displacement to ALL vertices (unified expansion)
6. Iterate until no penetration remains or max iterations reached

For multi-part outfits, virtual faces connect nearby vertices across parts
to ensure displacement propagates through the entire outfit as a unified whole.

Constraints satisfied:
- C1: Uses vertex-level SDF (no watertight mesh required)
- C2/C3/C4: Displacement field propagation preserves relative positions
- C5: Merges multi-part clothing for processing, splits on output
"""
import logging
import sys
import time
import concurrent.futures
from typing import List, Optional

import numpy as np
from scipy.spatial import cKDTree

logger = logging.getLogger(__name__)

# ============================================================
# 性能调试日志 - 写入文件（子进程 stdout 被隔离）
# ============================================================
_PERF_LOG_PATH = None

def _get_perf_log_path():
    """获取性能日志路径（在 error_report 目录下）"""
    global _PERF_LOG_PATH
    if _PERF_LOG_PATH is None:
        try:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            report_dir = os.path.join(base_dir, "error_report")
            os.makedirs(report_dir, exist_ok=True)
            _PERF_LOG_PATH = os.path.join(report_dir, "perf_debug.log")
        except Exception:
            _PERF_LOG_PATH = "perf_debug.log"
    return _PERF_LOG_PATH

def _perf_log(msg):
    """写入性能日志文件"""
    try:
        ts = time.strftime("%H:%M:%S")
        with open(_get_perf_log_path(), "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass

# ============================================================
# 多线程配置
# ============================================================
import os

def _get_thread_count() -> int:
    """获取实际线程数（0 = 自动检测物理核心数）"""
    n = int(os.environ.get("PENETRATION_FIX_THREADS", "0"))
    if n <= 0:
        # 使用物理核心数（逻辑核心数的一半作为保守估计）
        total = os.cpu_count() or 4
        n = max(1, total // 2)
    return min(n, total)

# ============================================================
# Numba 可选加速（运行时 JIT 编译，自动适配用户 CPU）
# ============================================================
_numba_available = False
try:
    from numba import njit
    _numba_available = True
    logger.info("Numba available - JIT acceleration enabled for penetration fix")
except ImportError:
    logger.info("Numba not available - using NumPy vectorized fallback")
except Exception as e:
    logger.warning(f"Numba initialization failed ({e}) - using NumPy vectorized fallback")


# ============================================================
# Cross-part Virtual Faces
# ============================================================

def _build_virtual_faces(
    merged_verts: np.ndarray,
    part_offsets: List[int],
    parts_list: List[dict],
    threshold: float = 0.02,
) -> Optional[np.ndarray]:
    """
    Build virtual faces connecting nearby vertices across different parts.

    Uses KDTree to find cross-part vertex pairs within threshold distance,
    creating "virtual edges" (2-vertex faces) to enable displacement propagation
    between adjacent but disconnected parts.

    Args:
        merged_verts: Merged vertices from all parts
        part_offsets: Starting vertex index for each part
        parts_list: List of part dicts
        threshold: Max distance for virtual connection (default 2cm)

    Returns:
        Virtual faces array shape (V, 2), or None if no connections found
    """
    if len(parts_list) < 2:
        return None

    virtual_faces = []
    tree = cKDTree(merged_verts)

    # Build part membership array for each vertex
    part_membership = np.zeros(len(merged_verts), dtype=np.int32)
    for pidx, offset in enumerate(part_offsets):
        part_size = len(parts_list[pidx].get("verts", parts_list[pidx].get("vertices", [])))
        part_membership[offset:offset + part_size] = pidx

    # Use query_ball_tree to find cross-part neighbors within threshold
    # This is more efficient than per-part querying
    neighbor_pairs = tree.query_ball_tree(tree, r=threshold, p=2)
    seen = set()
    
    for i, neighbors in enumerate(neighbor_pairs):
        part_i = part_membership[i]
        for j in neighbors:
            if j <= i:
                continue  # Avoid duplicates and self
            part_j = part_membership[j]
            if part_i != part_j:  # Cross-part connection
                key = (i, j)
                if key not in seen:
                    seen.add(key)
                    virtual_faces.append([i, j])

    if not virtual_faces:
        return None

    return np.array(virtual_faces, dtype=np.int32)


# ============================================================
# Numba JIT 加速版本（编译为机器码，自动适配用户 CPU）
# ============================================================

if _numba_available:
    @njit(cache=True, parallel=False)
    def _propagate_mesh_numba(
        displacement: np.ndarray,
        faces: np.ndarray,
        num_iterations: int,
        blend_factor: float,
    ) -> np.ndarray:
        """Numba JIT 编译版本 - 面拓扑传播"""
        result = displacement.copy().astype(np.float64)
        num_verts = len(result)
        num_faces = faces.shape[0]

        for _ in range(num_iterations):
            neighbor_sum = np.zeros(num_verts, dtype=np.float64)
            neighbor_count = np.zeros(num_verts, dtype=np.float64)

            for f in range(num_faces):
                # 获取面中有效顶点数（过滤 -1 填充）
                n_valid = 0
                for v in faces[f]:
                    if v >= 0:
                        n_valid += 1
                if n_valid < 2:
                    continue

                # 计算面平均
                face_sum = 0.0
                for v in faces[f]:
                    if v >= 0:
                        face_sum += result[v]
                avg = face_sum / n_valid

                # 累加到每个顶点
                for v in faces[f]:
                    if v >= 0:
                        neighbor_sum[v] += avg
                        neighbor_count[v] += 1

            # 混合更新
            for i in range(num_verts):
                if neighbor_count[i] > 0:
                    neighbor_avg = neighbor_sum[i] / neighbor_count[i]
                else:
                    neighbor_avg = result[i]
                result[i] = blend_factor * result[i] + (1.0 - blend_factor) * neighbor_avg

        return result.astype(np.float32)

    @njit(cache=True, parallel=False)
    def _propagate_spatial_numba(
        displacement: np.ndarray,
        verts: np.ndarray,
        csr_indices: np.ndarray,
        csr_indptr: np.ndarray,
        blend_factor: float,
    ) -> np.ndarray:
        """Numba JIT 编译版本 - 空间传播
        使用 CSR 稀疏格式存储邻居关系（Numba 不支持 list）
        """
        result = displacement.copy().astype(np.float64)
        num_verts = len(result)

        for i in range(num_verts):
            start = csr_indptr[i]
            end = csr_indptr[i + 1]
            if end - start <= 1:
                continue

            center_x = verts[i, 0]
            center_y = verts[i, 1]
            center_z = verts[i, 2]

            weighted_sum = 0.0
            weight_total = 0.0

            for k in range(start, end):
                j = csr_indices[k]
                if j == i:
                    continue

                dx = verts[j, 0] - center_x
                dy = verts[j, 1] - center_y
                dz = verts[j, 2] - center_z
                dist = (dx*dx + dy*dy + dz*dz)**0.5

                weight = 1.0 / (dist + 0.0005)
                weighted_sum += result[j] * weight
                weight_total += weight

            if weight_total > 0:
                weighted_avg = weighted_sum / weight_total
                result[i] = blend_factor * result[i] + (1.0 - blend_factor) * weighted_avg

        return result.astype(np.float32)


# ============================================================
# NumPy 向量化版本（无额外依赖，利用 bincount 聚合）
# ============================================================

def _propagate_mesh_numpy(
    displacement: np.ndarray,
    faces: np.ndarray,
    num_iterations: int = 3,
    blend_factor: float = 0.5,
) -> np.ndarray:
    """NumPy 向量化版本 - 使用 bincount 聚合替代 Python 循环"""
    if faces is None or len(faces) == 0:
        return displacement

    result = displacement.copy().astype(np.float64)
    num_verts = len(result)

    for _ in range(num_iterations):
        # 展平所有面顶点，过滤 -1
        flat_verts = faces[:, :3].ravel()
        valid_mask = flat_verts >= 0
        flat_verts = flat_verts[valid_mask]

        # 批量获取顶点位移值
        face_values = result[flat_verts]

        # 用 bincount 按顶点聚合求和与计数
        neighbor_sum = np.bincount(flat_verts, weights=face_values, minlength=num_verts)
        neighbor_count = np.bincount(flat_verts, minlength=num_verts).astype(np.float64)

        # 避免除零
        neighbor_count = np.maximum(neighbor_count, 1)
        neighbor_avg = neighbor_sum / neighbor_count

        # 混合更新
        result = blend_factor * result + (1.0 - blend_factor) * neighbor_avg

    return result.astype(np.float32)


# ============================================================
# 公开接口（自动选择最优实现）
# ============================================================

def _propagate_displacement_on_mesh(
    displacement: np.ndarray,
    faces: np.ndarray,
    num_iterations: int = 3,
    blend_factor: float = 0.5,
) -> np.ndarray:
    """
    Propagate displacement field across the mesh topology using face connectivity.

    Auto-selects Numba JIT version if available, otherwise falls back to
    NumPy vectorized implementation.
    """
    if faces is None or len(faces) == 0:
        return displacement

    if _numba_available:
        # 确保 faces 是 3 列（pad 2 列面）
        f = faces.copy()
        if f.shape[1] < 3:
            padded = np.zeros((len(f), 3), dtype=f.dtype)
            padded[:, :f.shape[1]] = f
            padded[:, f.shape[1]:] = -1
            f = padded
        return _propagate_mesh_numba(displacement, f, num_iterations, blend_factor)

    return _propagate_mesh_numpy(displacement, faces, num_iterations, blend_factor)


def _compute_single_vertex_propagation(i, neighbors, result, verts, blend_factor):
    """计算单个顶点的传播值（用于多线程并行）"""
    if len(neighbors) > 1:
        other = [j for j in neighbors if j != i]
        if other:
            center = verts[i]
            neighbor_verts = verts[other]
            dists = np.linalg.norm(neighbor_verts - center, axis=1)
            weights = 1.0 / (dists + 0.0005)
            weighted_avg = np.sum(result[other] * weights) / np.sum(weights)
            return blend_factor * result[i] + (1.0 - blend_factor) * weighted_avg
    return result[i]


def _propagate_displacement_spatial(
    displacement: np.ndarray,
    verts: np.ndarray,
    search_radius: float,
    num_iterations: int = 2,
    blend_factor: float = 0.4,
) -> np.ndarray:
    """
    Propagate displacement field using spatial proximity (KDTree).

    Performance hierarchy:
    1. Numba JIT (if available) - k-NN CSR format, compiled to machine code
    2. Multi-threaded Python - ThreadPoolExecutor parallel vertex processing

    使用 k-NN 替代 ball tree 限制邻居数，避免 O(N²) 退化。
    """
    if len(verts) == 0:
        return displacement

    t_spatial_start = time.perf_counter()
    tree = cKDTree(verts)
    num_verts = len(verts)
    num_threads = _get_thread_count()

    # 限制每个顶点最多查询的邻居数（避免 ball tree 返回数千个邻居）
    k_nn = min(50, num_verts - 1)

    if _numba_available:
        t_kd = time.perf_counter()
        # 使用 k-NN 替代 ball tree - 限制邻居数量
        from scipy.sparse import csr_matrix
        dists_k, indices_k = tree.query(verts, k=k_nn, workers=-1)
        t_kd = time.perf_counter() - t_kd

        # 过滤超出 search_radius 的邻居
        t_csr = time.perf_counter()
        rows = []
        cols = []
        for i in range(num_verts):
            for j_idx in range(k_nn):
                j = indices_k[i, j_idx]
                d = dists_k[i, j_idx]
                if d <= search_radius:
                    rows.append(i)
                    cols.append(j)

        # 构建 CSR 格式
        data = np.ones(len(rows), dtype=np.int32)
        csr = csr_matrix((data, (rows, cols)), shape=(num_verts, num_verts), dtype=np.int32)
        csr_indices = csr.indices
        csr_indptr = csr.indptr
        t_csr = time.perf_counter() - t_csr

        avg_neighbors = len(rows) / num_verts if num_verts else 0
        _perf_log(
            f"  [SPATIAL] kNN_query={t_kd:.3f}s, csr_build={t_csr:.3f}s, "
            f"edges={len(rows)}, avg_neighbors={avg_neighbors:.1f}, k={k_nn}"
        )

        t_numba = time.perf_counter()
        result = displacement.copy().astype(np.float32)
        verts_f64 = verts.astype(np.float64)
        for _ in range(num_iterations):
            result = _propagate_spatial_numba(
                result, verts_f64, csr_indices, csr_indptr, blend_factor
            )
        t_numba = time.perf_counter() - t_numba

        t_total = time.perf_counter() - t_spatial_start
        _perf_log(
            f"  [SPATIAL] numba_prop={t_numba:.3f}s, total={t_total:.3f}s"
        )
        return result
    else:
        # 多线程 Python 实现（降级路径）- 也使用 k-NN
        result = displacement.copy().astype(np.float64)
        dists_k, indices_k = tree.query(verts, k=k_nn, workers=-1)

        for iteration in range(num_iterations):
            new_result = result.copy()

            # 构建有效邻居列表（过滤超出半径的）
            neighbor_indices = []
            for i in range(num_verts):
                neighbors = []
                for j_idx in range(k_nn):
                    if dists_k[i, j_idx] <= search_radius:
                        neighbors.append(indices_k[i, j_idx])
                neighbor_indices.append(neighbors)

            if num_threads > 1 and num_verts > 1000:
                with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
                    futures = [
                        executor.submit(
                            _compute_single_vertex_propagation,
                            i, neighbors, result, verts, blend_factor
                        )
                        for i, neighbors in enumerate(neighbor_indices)
                    ]
                    for idx, future in enumerate(futures):
                        new_result[idx] = future.result()
            else:
                for i, neighbors in enumerate(neighbor_indices):
                    new_result[i] = _compute_single_vertex_propagation(
                        i, neighbors, result, verts, blend_factor
                    )

            result = new_result
        return result.astype(np.float32)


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
    smooth_iterations: int = 2,
) -> np.ndarray:
    """
    Displacement field-based penetration resolution.

    Detects penetrated clothing vertices using SDF approximation, computes
    a displacement field, propagates it across mesh topology and spatial
    proximity, then applies the displacement to all vertices. This ensures
    the entire outfit expands as a unified whole while preserving shape.

    Args:
        body_verts: Body vertices, shape (M, 3)
        body_normals: Body normals, shape (M, 3)
        cloth_verts: Clothing vertices, shape (N, 3)
        cloth_faces: Clothing faces, shape (F, 3) or (F, 2) for virtual edges.
            Used for topology-based displacement propagation.
        push_offset: Safety gap in meters (default 0.001 = 1mm)
        max_iterations: Max iteration count (default 8)
        smooth_iterations: Displacement propagation iterations (default 2)

    Returns:
        Modified clothing vertices with penetration resolved.
    """
    t_total_start = time.perf_counter()
    
    if body_verts.shape[0] == 0 or cloth_verts.shape[0] == 0:
        logger.warning("Empty input meshes, skipping penetration fix")
        return cloth_verts

    # ---- 性能调试：初始化信息 ----
    _numba_status = "JIT" if _numba_available else "NumPy/Python"
    _thread_count = _get_thread_count()
    _perf_log(
        f"[PERF] Penetration Fix: body_verts={body_verts.shape[0]}, "
        f"cloth_verts={cloth_verts.shape[0]}, "
        f"acceleration={_numba_status}, threads={_thread_count}"
    )

    body_tree = cKDTree(body_verts)
    deformed = cloth_verts.copy()
    prev_penetrated_count = float('inf')

    # Compute max_offset as a fraction of body bounding box diagonal
    body_diag = np.linalg.norm(body_verts.max(axis=0) - body_verts.min(axis=0))
    max_offset = body_diag * 0.05  # Max 5% of body diagonal

    # ---- 性能计时：每阶段累加 ----
    t_phase1_total = 0.0   # KDTree 查询
    t_phase2_total = 0.0   # 位移场计算
    t_phase3a_total = 0.0  # 网格拓扑传播
    t_phase3b_total = 0.0  # 空间传播
    t_phase4_total = 0.0   # 应用位移

    for iteration in range(max_iterations):
        # ---- Phase 1: Query K nearest neighbors for robust normal estimation ----
        t_phase1 = time.perf_counter()
        k_neighbors = 5
        dists_k, indices_k = body_tree.query(deformed, k=k_neighbors, workers=-1)
        
        nearest_normals = body_normals[indices_k]  # (N, K, 3)
        nearest_dists = dists_k  # (N, K)
        weights = 1.0 / (nearest_dists + 1e-6)  # (N, K)
        weights = weights / weights.sum(axis=1, keepdims=True)
        body_n_avg = np.sum(nearest_normals * weights[:, :, np.newaxis], axis=1)  # (N, 3)
        body_n_avg_norms = np.linalg.norm(body_n_avg, axis=1, keepdims=True)
        body_n_avg_norms = np.maximum(body_n_avg_norms, 1e-8)
        body_n_avg = body_n_avg / body_n_avg_norms
        
        dists = dists_k[:, 0]
        indices = indices_k[:, 0]
        body_n_at_v = body_normals[indices]
        to_cloth = deformed - body_verts[indices]
        sdf = np.sum(to_cloth * body_n_avg, axis=1)

        detection_threshold = max(push_offset * 10, 0.05)
        is_penetrated = (dists < detection_threshold) & (sdf < push_offset * 10)
        current_penetrated_count = int(is_penetrated.sum())
        t_phase1_total += time.perf_counter() - t_phase1
        
        if current_penetrated_count == 0:
            logger.info(
                f"Penetration fix converged at iteration {iteration}: "
                f"no penetration detected"
            )
            break

        if prev_penetrated_count > 0:
            change_ratio = abs(current_penetrated_count - prev_penetrated_count) / prev_penetrated_count
            if change_ratio < 0.02 and iteration > 2:
                logger.info(
                    f"Penetration fix converged at iteration {iteration}: "
                    f"change ratio {change_ratio:.4f} < 0.02"
                )
                break
        prev_penetrated_count = current_penetrated_count

        # ---- Phase 2: Compute displacement field ----
        t_phase2 = time.perf_counter()
        push_directions = body_n_avg.copy()
        dir_norms = np.linalg.norm(push_directions, axis=1, keepdims=True)
        dir_norms = np.maximum(dir_norms, 1e-8)
        push_directions = push_directions / dir_norms

        displacement = np.zeros(deformed.shape[0], dtype=np.float32)
        penetration_depth = np.maximum(push_offset - sdf, 0.0)
        displacement[is_penetrated] = np.clip(
            penetration_depth[is_penetrated] + push_offset,
            push_offset,
            max_offset
        )
        t_phase2_total += time.perf_counter() - t_phase2

        # ---- Phase 3a: Propagate via mesh topology (within each part) ----
        t_phase3a = time.perf_counter()
        if cloth_faces is not None and len(cloth_faces) > 0:
            displacement = _propagate_displacement_on_mesh(
                displacement, cloth_faces,
                num_iterations=smooth_iterations + 1,
                blend_factor=0.5,
            )
        t_phase3a_total += time.perf_counter() - t_phase3a

        # ---- Phase 3b: Propagate via spatial proximity (across parts) ----
        t_phase3b = time.perf_counter()
        search_radius = max_offset * 2.0
        displacement = _propagate_displacement_spatial(
            displacement, deformed,
            search_radius=search_radius,
            num_iterations=smooth_iterations,
            blend_factor=0.4,
        )
        t_phase3b_total += time.perf_counter() - t_phase3b

        # ---- Phase 3c: Safety floor for penetrated vertices ----
        original_push = np.clip(
            penetration_depth + push_offset,
            push_offset,
            max_offset
        )
        displacement = np.maximum(displacement, original_push * is_penetrated.astype(np.float32))

        # ---- Phase 4: Apply displacement along push directions ----
        t_phase4 = time.perf_counter()
        deformed += push_directions * displacement[:, np.newaxis]
        moved_count = int((displacement > 0).sum())
        t_phase4_total += time.perf_counter() - t_phase4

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

    # ---- 性能调试：输出耗时汇总 ----
    t_total_end = time.perf_counter()
    t_total = t_total_end - t_total_start
    _perf_log(
        f"[PERF] Penetration Fix Timing (total={t_total:.3f}s): "
        f"Phase1_KDTree={t_phase1_total:.3f}s, "
        f"Phase2_Displacement={t_phase2_total:.3f}s, "
        f"Phase3a_MeshProp={t_phase3a_total:.3f}s, "
        f"Phase3b_SpatialProp={t_phase3b_total:.3f}s, "
        f"Phase4_Apply={t_phase4_total:.3f}s"
    )

    return deformed


def resolve_penetration_for_parts(
    body_verts: np.ndarray,
    body_normals: np.ndarray,
    parts_list: List[dict],
    push_offset: float = 0.001,
    max_iterations: int = 8,
    smooth_iterations: int = 2,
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

    # ---- Build virtual faces for cross-part propagation ----
    # Virtual faces connect nearby vertices across parts, enabling displacement
    # propagation through topology rather than spatial proximity. This preserves
    # the relative positioning of decorative parts (like crests on belts).
    virtual_faces = _build_virtual_faces(merged, part_offsets, parts_list, threshold=0.02)
    if virtual_faces is not None:
        if merged_faces is not None:
            # Combine real faces (3 cols) with virtual faces (2 cols) by padding
            padded_virtual = np.pad(virtual_faces, ((0, 0), (0, 1)), mode='constant', constant_values=-1)
            merged_faces = np.concatenate([merged_faces, padded_virtual], axis=0)
        else:
            merged_faces = virtual_faces

    # ---- Run penetration fix on merged mesh ----
    resolved = resolve_penetration_octree(
        body_verts=body_verts,
        body_normals=body_normals,
        cloth_verts=merged,
        cloth_faces=merged_faces,
        push_offset=push_offset,
        max_iterations=max_iterations,
        smooth_iterations=smooth_iterations,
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
