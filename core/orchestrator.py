"""
Outfitter Orchestrator:
Routes between different deformation algorithms (IDW / Rigid MLS / BSW)
and coordinates mesh IO, parameters, and batch processing.
Supports parallel processing for multiple outfits via ProcessPoolExecutor
to fully utilize multi-core CPU for CPU-intensive deformation tasks.
"""
import os
import logging
import numpy as np
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import List, Optional, Callable
from .mesh_io import UnifiedMeshIO
from .deformer import batch_fit_multi_part_clothing as fit_idw
from .deformer_rmls import batch_fit_multi_part_clothing as fit_rmls
from .deformer_bsw import batch_fit_multi_part_clothing as fit_bsw
from .deformer_penetration_fix import resolve_penetration_for_parts
from .outfit_index import OutfitIndexManager

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# 统一变形算法入口
# ------------------------------------------------------------------

def deform_clothing(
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
    deform_algo="rmls",
    base_body_faces=None,
    k_neighbors=5,
    mls_alpha=1.0,
    # Penetration fix parameters
    use_penetration_fix=False,
    penetration_fix_push_offset=0.001,
    penetration_fix_max_iterations=8,
    penetration_fix_smooth_iterations=2,
):
    """
    统一变形算法入口。

    所有算法共享通用参数，算法专属参数（base_body_faces, k_neighbors, mls_alpha）
    仅在对应算法使用时生效。

    穿透修复参数：
        use_penetration_fix: 是否启用八叉树穿透修复
        penetration_fix_push_offset: 安全间隙（默认 0.001 = 1mm）
        penetration_fix_max_iterations: 最大迭代次数（默认 8）
        penetration_fix_smooth_iterations: 平滑迭代次数（默认 2）

    返回格式：
        [{"deformed_verts": np.ndarray, "deformed_normals": Optional[np.ndarray]}, ...]
    """
    if deform_algo == "bsw":
        if base_body_faces is None:
            raise ValueError("BSW 算法需要 base_body_faces 参数")
        results = fit_bsw(
            base_body_verts=base_body_verts,
            morphed_body_verts=morphed_body_verts,
            parts_list=parts_list,
            base_body_faces=base_body_faces,
            fit_threshold=fit_threshold,
            push_offset=push_offset,
            morphed_body_normals=morphed_body_normals,
            base_body_normals=base_body_normals,
            use_sdf=use_sdf,
            enable_gpu=enable_gpu,
            sdf_capture_radius=sdf_capture_radius,
            sdf_iterations=sdf_iterations,
        )
    elif deform_algo == "rmls":
        results = fit_rmls(
            base_body_verts=base_body_verts,
            morphed_body_verts=morphed_body_verts,
            parts_list=parts_list,
            fit_threshold=fit_threshold,
            push_offset=push_offset,
            morphed_body_normals=morphed_body_normals,
            base_body_normals=base_body_normals,
            use_sdf=use_sdf,
            enable_gpu=enable_gpu,
            sdf_capture_radius=sdf_capture_radius,
            sdf_iterations=sdf_iterations,
            k_neighbors=k_neighbors,
            mls_alpha=mls_alpha,
        )
    else:  # "idw"
        results = fit_idw(
            base_body_verts=base_body_verts,
            morphed_body_verts=morphed_body_verts,
            parts_list=parts_list,
            fit_threshold=fit_threshold,
            push_offset=push_offset,
            morphed_body_normals=morphed_body_normals,
            base_body_normals=base_body_normals,
            use_sdf=use_sdf,
            enable_gpu=enable_gpu,
            sdf_capture_radius=sdf_capture_radius,
            sdf_iterations=sdf_iterations,
        )

    # ---- Post-processing: Penetration Fix ----
    if use_penetration_fix and morphed_body_normals is not None:
        logger.info("Applying octree penetration fix after deformation...")
        try:
            resolved_verts = resolve_penetration_for_parts(
                body_verts=morphed_body_verts,
                body_normals=morphed_body_normals,
                parts_list=[
                    {"verts": results[i]["deformed_verts"], "faces": parts_list[i].get("faces")}
                    for i in range(len(results))
                ],
                push_offset=penetration_fix_push_offset,
                max_iterations=penetration_fix_max_iterations,
                smooth_iterations=penetration_fix_smooth_iterations,
            )
            for i, resolved in enumerate(resolved_verts):
                results[i]["deformed_verts"] = resolved
            logger.info("Penetration fix applied successfully.")
        except Exception as e:
            logger.error(f"Penetration fix failed: {e}", exc_info=True)
            # Fallback: return original deformation results
            logger.warning("Falling back to original deformation results.")

    return results


# ------------------------------------------------------------------
# Worker function for ProcessPoolExecutor (must be module-level)
# ------------------------------------------------------------------

def _deform_outfit_worker(
    outfit_path: str,
    ctx: dict
):
    """
    在子进程中执行单个 outfit 的加载、变形和导出。

    输入全部为可 pickle 的基本类型 / numpy 数组；
    不依赖主进程中的 GUI 或不可序列化对象。
    """
    # 解包上下文
    original_body_verts = ctx["original_body_verts"]
    target_body_verts = ctx["target_body_verts"]
    base_body_faces = ctx["base_body_faces"]
    morphed_body_normals = ctx["morphed_body_normals"]
    base_body_normals = ctx["base_body_normals"]
    fit_threshold = ctx["fit_threshold"]
    push_offset = ctx["push_offset"]
    use_sdf = ctx["use_sdf"]
    enable_gpu = ctx["enable_gpu"]
    sdf_capture_radius = ctx["sdf_capture_radius"]
    sdf_iterations = ctx["sdf_iterations"]
    deform_algo = ctx["deform_algo"]
    output_directory = ctx["output_directory"]
    target_body_path = ctx["target_body_path"]
    target_body_root_dir = ctx["target_body_root_dir"]
    outfit_root_dir = ctx["outfit_root_dir"]
    use_penetration_fix = ctx.get("use_penetration_fix", False)
    penetration_fix_push_offset = ctx.get("penetration_fix_push_offset", 0.001)
    penetration_fix_max_iterations = ctx.get("penetration_fix_max_iterations", 8)
    penetration_fix_smooth_iterations = ctx.get("penetration_fix_smooth_iterations", 2)

    # 加载 outfit（通过 mesh_io）
    outfit_data = UnifiedMeshIO.load_mesh_as_numpy(outfit_path)

    # 统一调用变形算法
    deformed_results = deform_clothing(
        base_body_verts=original_body_verts,
        morphed_body_verts=target_body_verts,
        parts_list=outfit_data["parts"],
        fit_threshold=fit_threshold,
        push_offset=push_offset,
        morphed_body_normals=morphed_body_normals,
        base_body_normals=base_body_normals,
        use_sdf=use_sdf,
        enable_gpu=enable_gpu,
        sdf_capture_radius=sdf_capture_radius,
        sdf_iterations=sdf_iterations,
        deform_algo=deform_algo,
        base_body_faces=base_body_faces,
        use_penetration_fix=use_penetration_fix,
        penetration_fix_push_offset=penetration_fix_push_offset,
        penetration_fix_max_iterations=penetration_fix_max_iterations,
        penetration_fix_smooth_iterations=penetration_fix_smooth_iterations,
    )

    # 写回变形结果
    for i, part in enumerate(outfit_data["parts"]):
        part["verts"] = deformed_results[i]["deformed_verts"]
        if deformed_results[i]["deformed_normals"] is not None:
            part["normals"] = deformed_results[i]["deformed_normals"]

    # 构建输出路径（始终导出为 .obj）
    out_file_path = build_output_path_for_target(
        output_directory,
        target_body_path,
        target_body_root_dir,
        outfit_root_dir,
        outfit_path,
    )
    if not out_file_path.lower().endswith(".obj"):
        out_file_path = out_file_path.rsplit(".", 1)[0] + ".obj"
    os.makedirs(os.path.dirname(out_file_path), exist_ok=True)

    # 导出 OBJ
    UnifiedMeshIO.save_as_obj(outfit_data, out_file_path)

    # 删除同名的 .pac 文件（避免旧数据干扰 3D 预览）
    pac_candidate = out_file_path.rsplit(".", 1)[0] + ".pac"
    if os.path.isfile(pac_candidate):
        try:
            os.remove(pac_candidate)
        except Exception:
            pass

    # 返回元信息供主进程更新 outfit_index（始终使用实际导出的 .obj 路径）
    original_outfit_rel = os.path.relpath(outfit_path, outfit_root_dir)
    return {
        "outfit_name": os.path.basename(outfit_path),
        "original_outfit_rel": original_outfit_rel,
        "exported_file_path": out_file_path,
    }


def get_target_body_folder(target_body_path: str, target_body_root_dir: str) -> str:
    """
    从 Target Body 文件路径中提取用于输出文件夹的路径，保留目录结构。

    规则：
    - 计算 target_body_path 相对于 target_body_root_dir 的相对路径
    - 去掉文件扩展名，作为输出目录前缀

    例如：
    - target_body_root_dir = "target_body"
    - target_body_path = "target_body/A/B/target_body.obj"
    - 返回: "A/B/target_body"
    """
    if not target_body_path or not target_body_root_dir:
        return ""

    try:
        rel = os.path.relpath(target_body_path, target_body_root_dir)
    except ValueError:
        # 跨盘符等异常，回退为仅使用文件名
        basename = os.path.basename(target_body_path)
        name, _ = os.path.splitext(basename)
        return name or ""

    # 去掉扩展名
    path_no_ext, _ = os.path.splitext(rel)
    return path_no_ext or ""


def build_output_path_for_target(
    output_directory: str,
    target_body_path: str,
    target_body_root_dir: str,
    outfit_root_dir: str,
    outfit_path: str
) -> str:
    """
    根据当前路径规则，计算某个 outfit 针对指定 target body 的导出路径：

    {output_directory}/{target_body_relative_folder}/{outfit_relative_path}

    例如：
    - target_body 相对路径: A/B/target_body.obj -> A/B/target_body
    - outfit 相对路径: character/model/xxx/outfit.pac
    - 输出: {output}/A/B/target_body/character/model/xxx/outfit.pac
    """
    folder = get_target_body_folder(target_body_path, target_body_root_dir)
    if not folder:
        return os.path.join(output_directory, os.path.relpath(outfit_path, outfit_root_dir))

    rel_path = os.path.relpath(outfit_path, outfit_root_dir)
    return os.path.join(output_directory, folder, rel_path)


class OutfitterOrchestrator:
    def __init__(self):
        pass

    def start_batch_process_for_target(
        self,
        original_body_path: str,
        target_body_path: str,
        outfit_file_paths: List[str],
        outfit_root_dir: str,
        output_directory: str,
        target_body_root_dir: str,
        fit_threshold: float = 0.12,
        push_offset: float = 0.0002,
        use_sdf: bool = False,
        enable_gpu: bool = False,
        sdf_capture_radius: float = 0.03,
        sdf_iterations: int = 3,
        deform_algo: str = "rmls",
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        root_dir: Optional[str] = None,
        cancel_callback: Optional[Callable[[], bool]] = None,
        max_workers: int = 1,
        index: Optional[OutfitIndexManager] = None,
        save_index: bool = True,
        # Penetration fix parameters
        use_penetration_fix: bool = False,
        penetration_fix_push_offset: float = 0.001,
        penetration_fix_max_iterations: int = 8,
        penetration_fix_smooth_iterations: int = 2,
    ) -> bool:
        """
        针对单个 target body，按新路径规则批量处理 outfit：
        输出路径：
        {output_directory}/{target_body_relative_folder}/{outfit_relative_path}

        :param root_dir: 项目根目录（用于 outfit_index）。如果未提供，将尝试从 output_directory 推断。
        :param cancel_callback: 可选的取消检查回调，每次处理 outfit 前调用；
                                如果返回 True，则停止处理并返回。
        :param max_workers: 并行线程数；<=1 时退化为串行。
        :param index: 可选的外部 OutfitIndexManager 实例。
                      - 如果由调用方传入（例如批处理），则使用它并共享索引；
                      - 否则内部创建并自行 load/save。
        :param save_index: 是否由本方法负责 save。
                           - 当由外部统一管理索引时，可设为 False，
                             由调用方在全部完成后统一 save。
        """
        own_index = index is None
        try:
            original_body_data = UnifiedMeshIO.load_mesh_as_numpy(original_body_path)
            target_body_data = UnifiedMeshIO.load_mesh_as_numpy(target_body_path)

            original_body_verts = np.concatenate(
                [p["verts"] for p in original_body_data["parts"]], axis=0
            )
            target_body_verts = np.concatenate(
                [p["verts"] for p in target_body_data["parts"]], axis=0
            )

            base_faces_list = []
            vert_offset = 0
            for p in original_body_data["parts"]:
                faces = p.get("faces")
                if faces is not None:
                    base_faces_list.append(faces + vert_offset)
                vert_offset += len(p["verts"])

            base_body_faces = (
                np.concatenate(base_faces_list, axis=0) if base_faces_list else None
            )

            # Build unified faces for morphed body (with vertex offsets applied)
            morphed_body_faces_list = []
            _vert_offset = 0
            for p in target_body_data["parts"]:
                faces = p.get("faces")
                if faces is not None:
                    morphed_body_faces_list.append(faces + _vert_offset)
                _vert_offset += len(p["verts"])
            morphed_body_faces = (
                np.concatenate(morphed_body_faces_list, axis=0)
                if morphed_body_faces_list
                else None
            )

            # Recompute normals from geometry for consistent normals at body seams
            if morphed_body_faces is not None and len(morphed_body_faces) > 0:
                try:
                    v = target_body_verts
                    f = morphed_body_faces
                    v0 = v[f[:, 0]]
                    v1 = v[f[:, 1]]
                    v2 = v[f[:, 2]]
                    face_normals = np.cross(v1 - v0, v2 - v0)
                    fn_norms = np.linalg.norm(face_normals, axis=1, keepdims=True)
                    fn_norms = np.maximum(fn_norms, 1e-8)
                    face_normals = face_normals / fn_norms
                    morphed_body_normals = np.zeros_like(v)
                    np.add.at(morphed_body_normals, f[:, 0], face_normals)
                    np.add.at(morphed_body_normals, f[:, 1], face_normals)
                    np.add.at(morphed_body_normals, f[:, 2], face_normals)
                    vn_norms = np.linalg.norm(morphed_body_normals, axis=1, keepdims=True)
                    vn_norms = np.maximum(vn_norms, 1e-8)
                    morphed_body_normals = morphed_body_normals / vn_norms
                    logger.info("Recomputed morphed body normals from geometry (seam-consistent).")
                except Exception as _e:
                    logger.warning(f"Failed to recompute normals: {_e}. Using original normals.")
                    target_body_normals_list = [
                        p["normals"] for p in target_body_data["parts"]
                        if p["normals"] is not None
                    ]
                    morphed_body_normals = (
                        np.concatenate(target_body_normals_list, axis=0)
                        if target_body_normals_list
                        else None
                    )
            else:
                target_body_normals_list = [
                    p["normals"] for p in target_body_data["parts"]
                    if p["normals"] is not None
                ]
                morphed_body_normals = (
                    np.concatenate(target_body_normals_list, axis=0)
                    if target_body_normals_list
                    else None
                )

            original_body_normals_list = [
                p["normals"] for p in original_body_data["parts"]
                if p["normals"] is not None
            ]
            base_body_normals = (
                np.concatenate(original_body_normals_list, axis=0)
                if original_body_normals_list
                else None
            )

            # 初始化 outfit_index（用于记录导出映射）
            # output_directory 通常是 exported_outfit，其父目录即为项目根目录。
            if root_dir is None:
                root_dir = os.path.abspath(os.path.join(output_directory, ".."))
            else:
                root_dir = os.path.abspath(root_dir)

            if own_index:
                index = OutfitIndexManager(root_dir, output_directory)
                index.load()

            target_folder_rel = get_target_body_folder(target_body_path, target_body_root_dir)
            if target_folder_rel:
                output_folder_rel = os.path.relpath(
                    os.path.join(output_directory, target_folder_rel),
                    root_dir,
                )
                target_body_file_rel = os.path.relpath(target_body_path, root_dir)
                index.add_target_body_folder(target_body_file_rel, output_folder_rel)

            total_outfits = len(outfit_file_paths)

            # 当 max_workers <= 1 时走原有串行流程，保证兼容性与调试方便
            if max_workers <= 1:
                self._run_serial(
                    outfit_file_paths=outfit_file_paths,
                    outfit_root_dir=outfit_root_dir,
                    output_directory=output_directory,
                    target_body_root_dir=target_body_root_dir,
                    target_body_path=target_body_path,
                    original_body_verts=original_body_verts,
                    target_body_verts=target_body_verts,
                    base_body_faces=base_body_faces,
                    morphed_body_normals=morphed_body_normals,
                    base_body_normals=base_body_normals,
                    fit_threshold=fit_threshold,
                    push_offset=push_offset,
                    use_sdf=use_sdf,
                    enable_gpu=enable_gpu,
                    sdf_capture_radius=sdf_capture_radius,
                    sdf_iterations=sdf_iterations,
                    deform_algo=deform_algo,
                    progress_callback=progress_callback,
                    index=index,
                    root_dir=root_dir,
                    cancel_callback=cancel_callback,
                    total_outfits=total_outfits,
                    save_index=(own_index and save_index),
                    use_penetration_fix=use_penetration_fix,
                    penetration_fix_push_offset=penetration_fix_push_offset,
                    penetration_fix_max_iterations=penetration_fix_max_iterations,
                    penetration_fix_smooth_iterations=penetration_fix_smooth_iterations,
                )
            else:
                # 并行处理：使用 ProcessPoolExecutor 以利用多核 CPU
                # 子进程返回元信息，主进程负责进度回调与 outfit_index 更新
                parallel_ctx = {
                    "original_body_verts": original_body_verts,
                    "target_body_verts": target_body_verts,
                    "base_body_faces": base_body_faces,
                    "morphed_body_normals": morphed_body_normals,
                    "base_body_normals": base_body_normals,
                    "fit_threshold": fit_threshold,
                    "push_offset": push_offset,
                    "use_sdf": use_sdf,
                    "enable_gpu": enable_gpu,
                    "sdf_capture_radius": sdf_capture_radius,
                    "sdf_iterations": sdf_iterations,
                    "deform_algo": deform_algo,
                    "output_directory": output_directory,
                    "target_body_path": target_body_path,
                    "target_body_root_dir": target_body_root_dir,
                    "outfit_root_dir": outfit_root_dir,
                    "use_penetration_fix": use_penetration_fix,
                    "penetration_fix_push_offset": penetration_fix_push_offset,
                    "penetration_fix_max_iterations": penetration_fix_max_iterations,
                    "penetration_fix_smooth_iterations": penetration_fix_smooth_iterations,
                }

                cancelled = False

                with ProcessPoolExecutor(max_workers=max_workers) as executor:
                    futures = {
                        executor.submit(_deform_outfit_worker, outfit_path, parallel_ctx): outfit_path
                        for outfit_path in outfit_file_paths
                    }

                    for fut in as_completed(futures):
                        # 定期检查取消
                        if not cancelled and cancel_callback is not None and cancel_callback():
                            cancelled = True
                            logger.info("Batch processing cancelled by user.")

                        # 获取子进程返回的元信息
                        try:
                            result = fut.result()
                        except Exception as e:
                            logger.error("Error processing outfit: %s", e, exc_info=True)
                            continue

                        outfit_name = result.get("outfit_name", "")
                        original_outfit_rel = result.get("original_outfit_rel", "")
                        exported_file_path = result.get("exported_file_path", "")

                        # 进度回调
                        if progress_callback:
                            try:
                                progress_callback(0, total_outfits, outfit_name)
                            except Exception:
                                pass

                        # 更新 outfit_index
                        if original_outfit_rel and exported_file_path:
                            try:
                                exported_file_rel = os.path.relpath(exported_file_path, root_dir)
                                index.add_outfit_file(original_outfit_rel, exported_file_rel)
                            except Exception:
                                pass

            # 仅在自己拥有 index 且需要保存时，才执行 save
            if own_index and save_index:
                try:
                    index.save()
                except Exception:
                    pass

            return True

        except Exception as e:
            logger.error(
                "Critical unhandled error in batch pipeline for target: %s", e, exc_info=True
            )
            # 发生严重错误时，如果是自己管理的 index，尝试保存已有条目
            if own_index and save_index and index is not None:
                try:
                    index.save()
                except Exception:
                    pass
            return False

    @staticmethod
    def _run_serial(
        outfit_file_paths,
        outfit_root_dir,
        output_directory,
        target_body_root_dir,
        target_body_path,
        original_body_verts,
        target_body_verts,
        base_body_faces,
        morphed_body_normals,
        base_body_normals,
        fit_threshold,
        push_offset,
        use_sdf,
        enable_gpu,
        sdf_capture_radius,
        sdf_iterations,
        deform_algo,
        progress_callback,
        index,
        root_dir,
        cancel_callback,
        total_outfits,
        save_index,
        use_penetration_fix=False,
        penetration_fix_push_offset=0.001,
        penetration_fix_max_iterations=8,
        penetration_fix_smooth_iterations=2,
    ) -> bool:
        """
        串行执行 outfit 处理（原有逻辑保持不变）。
        """
        for index_i, outfit_path in enumerate(outfit_file_paths):
            if cancel_callback is not None and cancel_callback():
                if save_index:
                    try:
                        index.save()
                    except Exception:
                        pass
                logger.info("Batch processing cancelled by user.")
                break

            outfit_name = os.path.basename(outfit_path)
            if progress_callback:
                progress_callback(index_i, total_outfits, outfit_name)

            outfit_data = UnifiedMeshIO.load_mesh_as_numpy(outfit_path)

            deformed_results = deform_clothing(
                base_body_verts=original_body_verts,
                morphed_body_verts=target_body_verts,
                parts_list=outfit_data["parts"],
                fit_threshold=fit_threshold,
                push_offset=push_offset,
                morphed_body_normals=morphed_body_normals,
                base_body_normals=base_body_normals,
                use_sdf=use_sdf,
                enable_gpu=enable_gpu,
                sdf_capture_radius=sdf_capture_radius,
                sdf_iterations=sdf_iterations,
                deform_algo=deform_algo,
                base_body_faces=base_body_faces,
                use_penetration_fix=use_penetration_fix,
                penetration_fix_push_offset=penetration_fix_push_offset,
                penetration_fix_max_iterations=penetration_fix_max_iterations,
                penetration_fix_smooth_iterations=penetration_fix_smooth_iterations,
            )

            for i, part in enumerate(outfit_data["parts"]):
                part["verts"] = deformed_results[i]["deformed_verts"]
                if deformed_results[i]["deformed_normals"] is not None:
                    part["normals"] = deformed_results[i]["deformed_normals"]

            out_file_path = build_output_path_for_target(
                output_directory,
                target_body_path,
                target_body_root_dir,
                outfit_root_dir,
                outfit_path,
            )
            if not out_file_path.lower().endswith(".obj"):
                out_file_path = out_file_path.rsplit(".", 1)[0] + ".obj"
            os.makedirs(os.path.dirname(out_file_path), exist_ok=True)
            UnifiedMeshIO.save_as_obj(outfit_data, out_file_path)

            # 删除同名的 .pac 文件（避免旧数据干扰 3D 预览）
            pac_candidate = out_file_path.rsplit(".", 1)[0] + ".pac"
            if os.path.isfile(pac_candidate):
                try:
                    os.remove(pac_candidate)
                except Exception:
                    pass

            try:
                original_outfit_rel = os.path.relpath(outfit_path, outfit_root_dir)
                exported_file_rel = os.path.relpath(out_file_path, root_dir)
                index.add_outfit_file(original_outfit_rel, exported_file_rel)
            except Exception:
                pass

        if save_index:
            try:
                index.save()
            except Exception:
                pass

        return True
