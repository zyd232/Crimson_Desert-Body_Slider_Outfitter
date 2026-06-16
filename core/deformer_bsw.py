import logging
import numpy as np
import trimesh
import trimesh.smoothing

# 复用现有的 SDF 兜底
from .deformer import SDFCollider

logger = logging.getLogger(__name__)


def batch_fit_multi_part_clothing(
    base_body_verts,
    morphed_body_verts,
    parts_list,
    base_body_faces=None,  # 接收真实的网格面片
    fit_threshold=0.12,
    push_offset=0.0002,
    morphed_body_normals=None,
    base_body_normals=None,
    use_sdf=False,
    enable_gpu=False,
    sdf_capture_radius=0.03,
    sdf_iterations=3
):
    """
    工业级 Barycentric Skin Wrap (BSW) 算法。
    依赖真实的网格面片拓扑 (Faces)，结合距离权重拉普拉斯松弛，完美解决顶点爆炸与裙摆褶皱。
    """
    logger.info(f"Starting Barycentric Skin Wrap (BSW) fitting. Parts count: {len(parts_list)}")
    
    if base_body_faces is None or len(base_body_faces) == 0:
        logger.error("BSW Algorithm requires base_body_faces, but none were provided!")
        raise ValueError("缺少身体面片拓扑，BSW算法无法运行。请检查网格解析。")

    # 1. 构建原身体的 Trimesh 对象
    base_mesh = trimesh.Trimesh(vertices=base_body_verts, faces=base_body_faces, process=False)
    
    # 初始化 SDF 碰撞器
    collider = None
    if use_sdf and (morphed_body_normals is not None):
        collider = SDFCollider(morphed_body_verts, morphed_body_normals, use_gpu=enable_gpu)

    results = []
    
    for part in parts_list:
        cloth_verts = part["verts"]
        cloth_normals = part.get("normals", None)
        
        # ==========================================
        # 阶段 1：绑定 (Bind) - 获取重心坐标与绝对高度
        # ==========================================
        closest_points, distances, triangle_ids = base_mesh.nearest.on_surface(cloth_verts)
        
        tri_vertex_indices = base_body_faces[triangle_ids]  # 形状: (N, 3)
        v1_b = base_body_verts[tri_vertex_indices[:, 0]]
        v2_b = base_body_verts[tri_vertex_indices[:, 1]]
        v3_b = base_body_verts[tri_vertex_indices[:, 2]]
        
        triangles_b = np.stack([v1_b, v2_b, v3_b], axis=1)
        bary_coords = trimesh.triangles.points_to_barycentric(triangles_b, closest_points)
        
        base_tri_normals = base_mesh.face_normals[triangle_ids]
        vector_to_cloth = cloth_verts - closest_points
        coord_z = np.sum(vector_to_cloth * base_tri_normals, axis=1)
        
        # 【预处理修正】: 解决先天穿模
        coord_z = np.maximum(coord_z, push_offset)

        # ==========================================
        # 阶段 2：形变 (Deform) - 100% 稳定的标准全局空间还原
        # ==========================================
        # 提取目标身体上对应的那 3 个锚点坐标
        v1_m = morphed_body_verts[tri_vertex_indices[:, 0]]
        v2_m = morphed_body_verts[tri_vertex_indices[:, 1]]
        v3_m = morphed_body_verts[tri_vertex_indices[:, 2]]
        
        # 标准 BSW 还原逻辑
        u = bary_coords[:, 0:1]
        v = bary_coords[:, 1:2]
        w = bary_coords[:, 2:3]
        new_surface_points = u * v1_m + v * v2_m + w * v3_m
        
        e1_m = v2_m - v1_m
        e2_m = v3_m - v1_m
        morphed_tri_normals = np.cross(e1_m, e2_m)
        norm_mag = np.linalg.norm(morphed_tri_normals, axis=1, keepdims=True)
        morphed_tri_normals = morphed_tri_normals / (norm_mag + 1e-8)
        
        deformed_verts = new_surface_points + coord_z[:, np.newaxis] * morphed_tri_normals

        # ==========================================
        # 阶段 2.5：悬空区域的轻量级特征保持 Taubin 松弛
        # ==========================================
        cloth_faces = part.get("faces")
        if cloth_faces is not None and len(cloth_faces) > 0:
            try:
                # 1. 拓扑形态清洗与局部安全防御
                cloth_faces_np = np.array(cloth_faces, dtype=np.int32).reshape(-1, 3)
                if np.max(cloth_faces_np) >= len(deformed_verts):
                    unique_v, inverse_idx = np.unique(cloth_faces_np, return_inverse=True)
                    cloth_faces_np = inverse_idx.reshape(-1, 3)
                
                if np.max(cloth_faces_np) < len(deformed_verts):
                    cloth_mesh = trimesh.Trimesh(vertices=deformed_verts.copy(), faces=cloth_faces_np, process=False)
                    
                    # 【核心微调】：仅保留 4 次极轻量迭代。
                    # 4次迭代的能量刚好够卸掉 BSW 局部面片不规则旋转引发的漩涡拉扯力，
                    # 且绝对来不及模糊掉皮带扣、皮革边缘等高频立体厚度特征！
                    trimesh.smoothing.filter_taubin(cloth_mesh, iterations=4)
                    smoothed_verts = cloth_mesh.vertices
                    
                    # 2. 距离权重掩膜（保持原本优雅的过渡）
                    d_min = 0.003
                    d_max = 0.020
                    abs_depth = np.abs(coord_z)
                    smooth_weights = np.clip((abs_depth - d_min) / (d_max - d_min), 0.0, 1.0)[:, np.newaxis]
                    
                    # 3. 线性插值混合
                    deformed_verts = deformed_verts * (1.0 - smooth_weights) + smoothed_verts * smooth_weights
                    
                    # 4. 刷新衣服自身法线，供后面的标准 SDF 穿模解算使用
                    if cloth_normals is not None:
                        cloth_mesh.vertices = deformed_verts
                        cloth_normals = cloth_mesh.vertex_normals.copy()
            except Exception as smooth_err:
                logger.error(f"Taubin relaxation failed on part {part.get('name')}: {smooth_err}")

        # ==========================================
        # 阶段 3：SDF 微小穿模兜底
        # ==========================================
        if collider is not None:
            final_verts = collider.resolve(
                deformed_verts,
                cloth_normals=cloth_normals,
                push_offset=push_offset,
                iterations=sdf_iterations,
                max_penetration=sdf_capture_radius,
            )
        else:
            final_verts = deformed_verts.copy()

        results.append({
            "deformed_verts": final_verts,
            "deformed_normals": cloth_normals
        })

    logger.info("BSW task completed successfully with topological optimizations.")
    return results