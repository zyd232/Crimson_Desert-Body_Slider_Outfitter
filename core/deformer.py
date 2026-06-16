import logging
import numpy as np
from scipy.spatial import cKDTree

logger = logging.getLogger(__name__)

# ==========================================
# GPU 环境安全动态检测
# ==========================================
HAS_GPU = False
cp = None
try:
    import cupy as cp
    if cp.cuda.is_available():
        HAS_GPU = True
    else:
        logger.info("Logging: CuPy loaded but CUDA not available. Falling back to CPU mode.")
except ImportError as e:
    logger.info(f"Logging: Failed to load CuPy, falling back to CPU mode. Reason: {e}")
except Exception as e:
    logger.info(f"Logging: Failed to initialize CuPy, falling back to CPU mode. Reason: {e}")


class SDFCollider:
    """
    高级算法：自适应符号距离场 (SDF) 碰撞求解器
    支持 CPU (SciPy Tree) 与 GPU (CuPy Matrix-Parallel) 双轨驱动
    """
    def __init__(self, target_verts, target_normals, use_gpu=False):
        self.use_gpu = use_gpu and HAS_GPU
        self.target_verts = target_verts
        self.target_normals = target_normals
        
        self.cpu_tree = cKDTree(self.target_verts)
        
        if self.use_gpu:
            self.gpu_verts = cp.asarray(self.target_verts, dtype=cp.float32)
            self.gpu_normals = cp.asarray(self.target_normals, dtype=cp.float32)
            logger.info("SDFCollider successfully initialized in GPU (CuPy) mode.")
        else:
            logger.info("SDFCollider initialized in CPU (SciPy Tree) mode.")

    def resolve(self, cloth_verts, cloth_normals=None, push_offset=0.0002, iterations=3, max_penetration=0.03):
        if self.use_gpu:
            return self._resolve_gpu(cloth_verts, cloth_normals, push_offset, iterations, max_penetration)
        else:
            return self._resolve_cpu(cloth_verts, cloth_normals, push_offset, iterations, max_penetration)

    def _resolve_gpu(self, cloth_verts, cloth_normals, push_offset, iterations, max_penetration):
        c_verts = cp.asarray(cloth_verts, dtype=cp.float32)
        c_norms = cp.asarray(cloth_normals, dtype=cp.float32) if cloth_normals is not None else None
        
        num_target_verts = len(self.gpu_verts)
        max_matrix_elements = 15_000_000  
        calculated_batch = max_matrix_elements // num_target_verts
        batch_size = max(256, min(int(calculated_batch), 4096))  
        
        for num_iter in range(iterations):
            for i in range(0, len(c_verts), batch_size):
                end_idx = min(i + batch_size, len(c_verts))
                batch_verts = c_verts[i:end_idx]
                
                diff = batch_verts[:, cp.newaxis, :] - self.gpu_verts[cp.newaxis, :, :]
                dist_sq = cp.sum(diff ** 2, axis=2)
                closest_indices = cp.argmin(dist_sq, axis=1)
                
                target_v = self.gpu_verts[closest_indices]
                target_n = self.gpu_normals[closest_indices]
                
                to_cloth_vec = batch_verts - target_v
                sdf_dist = cp.sum(to_cloth_vec * target_n, axis=1)
                
                # 严格对齐自适应参数维度，防止末尾残余 batch 广播错位
                if isinstance(max_penetration, np.ndarray):
                    current_max_pen = cp.asarray(max_penetration[i:end_idx], dtype=cp.float32)
                else:
                    current_max_pen = max_penetration
                
                penetrated_mask = (sdf_dist < push_offset) & (sdf_dist > -current_max_pen)
                
                if cp.any(penetrated_mask):
                    push_target = push_offset
                    if c_norms is not None:
                        batch_norms = c_norms[i:end_idx]
                        dot_p = cp.sum(target_n * batch_norms, axis=1)
                        # 放宽夹角因子下限到 0.04，确保极度尖锐表面产生足够的推开气垫
                        angle_factor = cp.clip(dot_p, 0.04, 1.0)
                        push_target = push_offset / angle_factor

                    push_needed = push_target - sdf_dist
                    batch_verts[penetrated_mask] += target_n[penetrated_mask] * push_needed[penetrated_mask, cp.newaxis]
                
                c_verts[i:end_idx] = batch_verts
                
        return cp.asnumpy(c_verts)

    def _resolve_cpu(self, cloth_verts, cloth_normals, push_offset, iterations, max_penetration):
        deformed = cloth_verts.copy()
        for num_iter in range(iterations):
            dists, indices = self.cpu_tree.query(deformed, k=1, workers=-1)
            
            target_v = self.target_verts[indices]
            target_n = self.target_normals[indices]
            
            to_cloth_vec = deformed - target_v
            sdf_dist = np.sum(to_cloth_vec * target_n, axis=1)
            
            current_max_pen = max_penetration if not isinstance(max_penetration, np.ndarray) else max_penetration
            penetrated_mask = (sdf_dist < push_offset) & (sdf_dist > -current_max_pen)
            
            if np.any(penetrated_mask):
                push_target = np.full_like(sdf_dist, push_offset)
                if cloth_normals is not None:
                    dot_p = np.sum(target_n * cloth_normals, axis=1)
                    angle_factor = np.clip(dot_p, 0.04, 1.0)
                    push_target = push_offset / angle_factor
                    
                push_needed = push_target - sdf_dist
                deformed[penetrated_mask] += target_n[penetrated_mask] * push_needed[penetrated_mask, np.newaxis]
                
        return deformed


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
    sdf_iterations=3
):
    """
    原始 IDW 算法入口（保持基础向后兼容性）
    """
    logger.info(f"Starting Base IDW batch fitting. Parts count: {len(parts_list)}")
    base_tree = cKDTree(base_body_verts)
    collider = None
    if use_sdf and morphed_body_normals is not None:
        collider = SDFCollider(morphed_body_verts, morphed_body_normals, use_gpu=enable_gpu)

    results = []
    for part in parts_list:
        cloth_verts = part.get("verts", part.get("vertices"))
        cloth_normals = part.get("normals", None)
        
        dists, indices = base_tree.query(cloth_verts, k=1, workers=-1)
        displacements = morphed_body_verts - base_body_verts
        deformed_verts = cloth_verts + displacements[indices]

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
            if cloth_normals is not None:
                final_verts += cloth_normals * push_offset

        results.append({
            "deformed_verts": final_verts,
            "deformed_normals": cloth_normals
        })
    return results