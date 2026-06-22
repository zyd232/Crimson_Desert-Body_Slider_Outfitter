"""
Rigid MLS (Moving Least Squares) based clothing deformer.
Features Feature-Adaptive Push Offset (User Inspired) with High Sensitivity.
"""
import logging
import numpy as np
import trimesh
from scipy.spatial import cKDTree

logger = logging.getLogger(__name__)

from .deformer import SDFCollider

def batch_fit_multi_part_clothing(
    base_body_verts,
    morphed_body_verts,
    parts_list,
    fit_threshold=0.12,
    push_offset=0.0002,
    morphed_body_normals=None,
    base_body_normals=None,
    use_sdf=False,
    enable_gpu=False,
    sdf_capture_radius=0.03,
    sdf_iterations=3,
    k_neighbors=5,
    mls_alpha=1.0
):
    logger.info(f"Starting Rigid MLS batch fitting. Parts count: {len(parts_list)}")

    base_tree = cKDTree(base_body_verts)
    
    collider = None
    if use_sdf and morphed_body_normals is not None:
        collider = SDFCollider(morphed_body_verts, morphed_body_normals, use_gpu=enable_gpu)

    results = []
    
    # 提前计算身体每个顶点的真实形变距离，用于区分“胸部(形变大)”和“腿部(形变小)”
    body_displacements = np.linalg.norm(morphed_body_verts - base_body_verts, axis=1)
    
    for part in parts_list:
        cloth_verts = part.get("verts", part.get("vertices"))
        cloth_normals = part.get("normals", None)

        # ==========================================
        # 阶段 1: 纯粹的 Rigid MLS 空间解算
        # ==========================================
        dists, indices = base_tree.query(cloth_verts, k=k_neighbors, workers=-1)
        
        p = base_body_verts[indices] 
        q = morphed_body_verts[indices] 

        weights = 1.0 / (dists**2 + 1e-8)**mls_alpha
        weights_sum = np.sum(weights, axis=1, keepdims=True)
        w = weights / weights_sum 

        p_star = np.sum(w[:, :, np.newaxis] * p, axis=1, keepdims=True)
        q_star = np.sum(w[:, :, np.newaxis] * q, axis=1, keepdims=True)

        p_centered = p - p_star 
        q_centered = q - q_star 

        cov = np.einsum('nki, nk, nkj -> nij', p_centered, w, q_centered)
        U, S, V = np.linalg.svd(cov)
        V = V.transpose(0, 2, 1)
        Ut = U.transpose(0, 2, 1)
        R = np.matmul(V, Ut) 

        det = np.linalg.det(R)
        reflection_mask = det < 0
        if np.any(reflection_mask):
            V_corrected = V.copy()
            V_corrected[reflection_mask, :, 2] *= -1
            R[reflection_mask] = np.matmul(V_corrected[reflection_mask], Ut[reflection_mask])

        # 获取 MLS 运算后的初步顶点 (此时厚绑带得到了完美保留，胸部可能轻微穿模)
        v_centered = cloth_verts - p_star[:, 0, :]
        v_rotated = np.einsum('nij, nj -> ni', R, v_centered)
        deformed_verts = q_star[:, 0, :] + v_rotated

        # ==========================================
        # 阶段 1.2: 法线变换（R 矩阵旋转 + trimesh 重算混合）
        # ==========================================
        deformed_normals = None
        if cloth_normals is not None:
            # 第一步：使用 R 刚性旋转矩阵变换原始法线
            normals_rotated = np.einsum('nij, nj -> ni', R, cloth_normals)
            norm_mag = np.linalg.norm(normals_rotated, axis=1, keepdims=True)
            normals_rotated = normals_rotated / (norm_mag + 1e-8)

            # 第二步：如果有 faces 拓扑，用 trimesh 重新计算法线
            cloth_faces = part.get("faces")
            if cloth_faces is not None and len(cloth_faces) > 0:
                try:
                    cloth_faces_np = np.array(cloth_faces, dtype=np.int32).reshape(-1, 3)
                    if np.max(cloth_faces_np) < len(deformed_verts):
                        temp_mesh = trimesh.Trimesh(
                            vertices=deformed_verts.copy(),
                            faces=cloth_faces_np,
                            process=False
                        )
                        normals_recomputed = temp_mesh.vertex_normals
                        # 第三步：混合两种法线（50/50 平均）
                        deformed_normals = (normals_rotated + normals_recomputed) / 2.0
                except Exception as e:
                    logger.debug(f"Trimesh normal recomputation skipped: {e}")
                    deformed_normals = normals_rotated
            else:
                # 无 faces 拓扑，降级为纯 R 矩阵旋转
                deformed_normals = normals_rotated

            # 最终归一化
            norm_mag = np.linalg.norm(deformed_normals, axis=1, keepdims=True)
            deformed_normals = deformed_normals / (norm_mag + 1e-8)

        # ==========================================
        # 阶段 1.5: 构建逐顶点动态推离数组 (核心修复)
        # ==========================================
        morphed_tree = cKDTree(morphed_body_verts)
        _, b_indices = morphed_tree.query(deformed_verts, k=1)
        vertex_body_disp = body_displacements[b_indices]

        # 如果身体形变 < 3mm (如腿部)，不干预，仅保留 0.0002 空气层
        # 如果身体形变 > 15mm (如大胸)，应用用户输入的 push_offset (如 0.0045)
        delta_min = 0.003
        delta_max = 0.015
        influence = np.clip((vertex_body_disp - delta_min) / (delta_max - delta_min), 0.0, 1.0)
        
        baseline_push = 0.0002
        if push_offset > baseline_push:
            # 这是一个 (N,) 形状的数组，每个顶点都有自己专属的推离值
            dynamic_push_array = baseline_push + (push_offset - baseline_push) * influence
        else:
            dynamic_push_array = np.full_like(influence, push_offset)

        # ==========================================
        # 阶段 2: 安全的 SDF 碰撞处理
        # ==========================================
        if collider is not None:
            logger.info("Resolving collisions using Array-Driven SDF Collider...")
            
            # 【修复炸刺】：严厉限制 SDF 的搜索半径，最大不超过 2.5cm，防止抓到对侧身体
            safe_capture_radius = min(sdf_capture_radius, 0.025)
            
            # 将 (N,) 的数组传给 push_offset。
            # SDF 现在会智能地把胸部推离 0.0045，而对本来就在 0.0002 之外的腿部绑带完全不采取动作！
            final_verts = collider.resolve(
                deformed_verts,
                cloth_normals=deformed_normals,
                push_offset=dynamic_push_array,
                iterations=sdf_iterations,
                max_penetration=safe_capture_radius,
            )
        else:
            # 未开启 SDF 时的降级处理
            final_verts = deformed_verts.copy()
            if cloth_normals is not None:
                final_verts += cloth_normals * dynamic_push_array[:, np.newaxis]

        results.append({
            "deformed_verts": final_verts,
            "deformed_normals": deformed_normals
        })

    return results