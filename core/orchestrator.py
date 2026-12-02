"""
Outfitter Orchestrator:
Routes between different deformation algorithms (IDW / Rigid MLS / BSW)
and coordinates mesh IO, parameters, and batch processing.
Supports parallel processing for multiple outfits via ProcessPoolExecutor
to fully utilize multi-core CPU for CPU-intensive deformation tasks.
"""
import os
import logging
import traceback
import numpy as np
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import List, Optional, Callable, Dict
from .mesh_io import UnifiedMeshIO
from .deformer import batch_fit_multi_part_clothing as fit_idw
from .deformer_rmls import batch_fit_multi_part_clothing as fit_rmls
from .deformer_bsw import batch_fit_multi_part_clothing as fit_bsw
from .deformer_penetration_fix import resolve_penetration_for_parts
from .outfit_index import OutfitIndexManager
from .outfit_config_manager import OutfitConfigManager

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Per-outfit failure tracking
# ------------------------------------------------------------------

def _format_outfit_failure(
    outfit_path: str,
    outfit_root_dir: str,
    exc: BaseException,
) -> Dict[str, str]:
    """
    把一个 outfit 的失败整理成一条记录，并写入日志。

    单个文件失败（PAC 解析失败、几何异常等）不应该中断整批处理，
    因此记录失败原因后跳过该文件继续处理下一个。

    返回 dict：
    - outfit:    相对 outfit_root_dir 的路径（界面展示用）
    - path:      绝对路径
    - error:     "异常类型: 消息"
    - traceback: 完整 traceback 文本（写入错误报告用）
    """
    try:
        rel = os.path.relpath(outfit_path, outfit_root_dir)
    except Exception:
        rel = outfit_path
    try:
        tb_text = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
    except Exception:
        tb_text = "(traceback unavailable)"
    record = {
        "outfit": rel,
        "path": outfit_path,
        "error": f"{type(exc).__name__}: {exc}",
        "traceback": tb_text,
    }
    logger.error("Skipping outfit %s: %s", rel, record["error"], exc_info=exc)
    return record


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
    deform_algo="rmls",
    base_body_faces=None,
    k_neighbors=5,
    mls_alpha=1.0,
):
    """
    统一变形算法入口。

    所有算法共享通用参数，算法专属参数（base_body_faces, k_neighbors, mls_alpha）
    仅在对应算法使用时生效。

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
        )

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
    deform_algo = ctx["deform_algo"]
    output_directory = ctx["output_directory"]
    target_body_path = ctx["target_body_path"]
    target_body_root_dir = ctx["target_body_root_dir"]
    outfit_root_dir = ctx["outfit_root_dir"]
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
        deform_algo=deform_algo,
        base_body_faces=base_body_faces,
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
        deform_algo: str = "rmls",
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
        root_dir: Optional[str] = None,
        cancel_callback: Optional[Callable[[], bool]] = None,
        max_workers: int = 1,
        index: Optional[OutfitIndexManager] = None,
        save_index: bool = True,
        failures: Optional[List[Dict[str, str]]] = None,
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
        :param failures: 可选的失败收集列表。单个 outfit 处理失败时不会中断
                         整批，而是把 {"outfit", "path", "error", "traceback"}
                         追加到这里（由调用方负责最终汇报）。
        :return: True 表示流水线本身跑完了（可能有个别 outfit 被跳过，
                 见 failures）；False 表示出现了中断整批的致命错误。
        """
        own_index = index is None
        own_failures: List[Dict[str, str]] = []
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
                    deform_algo=deform_algo,
                    progress_callback=progress_callback,
                    index=index,
                    root_dir=root_dir,
                    cancel_callback=cancel_callback,
                    total_outfits=total_outfits,
                    save_index=(own_index and save_index),
                    failures=own_failures,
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
                    "deform_algo": deform_algo,
                    "output_directory": output_directory,
                    "target_body_path": target_body_path,
                    "target_body_root_dir": target_body_root_dir,
                    "outfit_root_dir": outfit_root_dir,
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
                            # 单个 outfit 失败：记录并跳过，不影响其它文件
                            own_failures.append(
                                _format_outfit_failure(
                                    futures[fut], outfit_root_dir, e
                                )
                            )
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

            # 汇总本次调用的失败清单（单个 outfit 失败不会中断整批）
            if failures is not None:
                failures.extend(own_failures)
            if own_failures:
                logger.warning(
                    "%d outfit(s) failed and were skipped: %s",
                    len(own_failures),
                    "; ".join(f.get("outfit", "?") for f in own_failures),
                )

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
            # 把已经跳过的失败一并交回调用方，避免汇报时丢条目
            if failures is not None:
                failures.extend(own_failures)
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
        deform_algo,
        progress_callback,
        index,
        root_dir,
        cancel_callback,
        total_outfits,
        save_index,
        failures: Optional[List[Dict[str, str]]] = None,
    ) -> bool:
        """
        串行执行 outfit 处理。

        单个 outfit 失败（PAC 解析失败、几何异常等）不会中断整批：
        记录失败原因后跳过该文件，继续处理下一个。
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

            try:
                outfit_data = UnifiedMeshIO.load_mesh_as_numpy(outfit_path)

                deformed_results = deform_clothing(
                    base_body_verts=original_body_verts,
                    morphed_body_verts=target_body_verts,
                    parts_list=outfit_data["parts"],
                    fit_threshold=fit_threshold,
                    push_offset=push_offset,
                    morphed_body_normals=morphed_body_normals,
                    base_body_normals=base_body_normals,
                    deform_algo=deform_algo,
                    base_body_faces=base_body_faces,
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
            except Exception as e:
                # 单个 outfit 失败：记录 + 跳过，继续下一个
                record = _format_outfit_failure(outfit_path, outfit_root_dir, e)
                if failures is not None:
                    failures.append(record)
                continue

        if save_index:
            try:
                index.save()
            except Exception:
                pass

        return True


# ------------------------------------------------------------------
# Penetration Fix Only — 不依赖 Target Body，直接对 Original Outfit 处理
# ------------------------------------------------------------------

def build_penetration_fix_output_path(
    output_directory: str,
    outfit_root_dir: str,
    outfit_path: str,
) -> str:
    """
    构建 Penetration Fix 的导出路径：
    {output_directory}/custom/penetration_fix/{outfit_relative_path}.obj

    output_directory 已经是 exported_outfit/{char_id}，无需再加 char_id。
    """
    rel_path = os.path.relpath(outfit_path, outfit_root_dir)
    out_path = os.path.join(
        output_directory, "custom", "penetration_fix", rel_path
    )
    # 确保以 .obj 结尾
    if not out_path.lower().endswith(".obj"):
        out_path = out_path.rsplit(".", 1)[0] + ".obj"
    return out_path


def _penetration_fix_outfit_worker(
    outfit_path: str,
    ctx: dict,
):
    """
    在子进程中执行单个 outfit 的 Penetration Fix 处理。

    不依赖 Target Body，直接使用 Original Body 作为碰撞体，
    使服装向外膨胀以消除与 Original Body 的穿透。
    """
    original_body_verts = ctx["original_body_verts"]
    body_faces = ctx["body_faces"]
    output_directory = ctx["output_directory"]
    char_id = ctx["char_id"]
    outfit_root_dir = ctx["outfit_root_dir"]
    push_offset = ctx.get("push_offset", 0.001)
    max_iterations = ctx.get("max_iterations", 8)
    smooth_iterations = ctx.get("smooth_iterations", 2)

    # 加载 outfit
    outfit_data = UnifiedMeshIO.load_mesh_as_numpy(outfit_path)

    # 计算 body normals（从 geometry）
    body_normals = None
    if body_faces is not None and len(body_faces) > 0:
        try:
            v = original_body_verts
            f = body_faces
            v0 = v[f[:, 0]]
            v1 = v[f[:, 1]]
            v2 = v[f[:, 2]]
            face_normals = np.cross(v1 - v0, v2 - v0)
            fn_norms = np.linalg.norm(face_normals, axis=1, keepdims=True)
            fn_norms = np.maximum(fn_norms, 1e-8)
            face_normals = face_normals / fn_norms
            body_normals = np.zeros_like(v)
            np.add.at(body_normals, f[:, 0], face_normals)
            np.add.at(body_normals, f[:, 1], face_normals)
            np.add.at(body_normals, f[:, 2], face_normals)
            vn_norms = np.linalg.norm(body_normals, axis=1, keepdims=True)
            vn_norms = np.maximum(vn_norms, 1e-8)
            body_normals = body_normals / vn_norms
        except Exception as _e:
            logger.warning(f"Failed to compute body normals: {_e}")

    if body_normals is None:
        # 回退：使用 outfit 自带的 normals 或统一向上
        body_normals = np.zeros_like(original_body_verts)
        body_normals[:, 1] = 1.0

    # 应用 Penetration Fix
    resolved_verts = resolve_penetration_for_parts(
        body_verts=original_body_verts,
        body_normals=body_normals,
        parts_list=[
            {"verts": outfit_data["parts"][i]["verts"],
             "faces": outfit_data["parts"][i].get("faces")}
            for i in range(len(outfit_data["parts"]))
        ],
        push_offset=push_offset,
        max_iterations=max_iterations,
        smooth_iterations=smooth_iterations,
    )

    # 写回结果
    for i, resolved in enumerate(resolved_verts):
        outfit_data["parts"][i]["verts"] = resolved

    # 构建输出路径
    out_file_path = build_penetration_fix_output_path(
        output_directory, outfit_root_dir, outfit_path
    )
    os.makedirs(os.path.dirname(out_file_path), exist_ok=True)

    # 导出 OBJ
    UnifiedMeshIO.save_as_obj(outfit_data, out_file_path)

    # 删除同名的 .pac 文件
    pac_candidate = out_file_path.rsplit(".", 1)[0] + ".pac"
    if os.path.isfile(pac_candidate):
        try:
            os.remove(pac_candidate)
        except Exception:
            pass

    # 返回元信息
    original_outfit_rel = os.path.relpath(outfit_path, outfit_root_dir)
    exported_file_rel = os.path.relpath(
        out_file_path,
        os.path.dirname(output_directory),  # root_dir
    )
    return {
        "outfit_name": os.path.basename(outfit_path),
        "original_outfit_rel": original_outfit_rel,
        "exported_file_path": out_file_path,
        "exported_file_rel": exported_file_rel,
    }

    # ------------------------------------------------------------------
    # OutfitterOrchestrator 扩展方法（作为独立函数避免 self 绑定问题）
    # ------------------------------------------------------------------


def start_penetration_fix_for_outfits(
    original_body_path: str,
    outfit_file_paths: List[str],
    outfit_root_dir: str,
    output_directory: str,
    char_id: str,
    root_dir: str,
    push_offset: float = 0.001,
    max_iterations: int = 8,
    smooth_iterations: int = 2,
    max_workers: int = 1,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
    cancel_callback: Optional[Callable[[], bool]] = None,
    failures: Optional[List[Dict[str, str]]] = None,
) -> bool:
    """
    对 outfit 文件直接应用 Penetration Fix，不依赖 Target Body。

    流程：
    1. 加载 original_body（作为 body 碰撞体）
    2. 对每个 outfit：
       a. 加载 outfit 原始模型
       b. 调用 resolve_penetration_for_parts(body=original_body, cloth=outfit)
       c. 导出到 exported_outfit/{char_id}/custom/penetration_fix/{outfit_rel}.obj
       d. 更新 outfit_config/{char_id}.json

    :param original_body_path: Original Body 文件的绝对路径（作为碰撞体）
    :param outfit_file_paths: 原始 outfit 文件路径列表
    :param outfit_root_dir: original_outfit/{char_id} 目录
    :param output_directory: exported_outfit 的绝对路径
    :param char_id: 角色 ID
    :param root_dir: 项目根目录
    :param push_offset: 安全间隙（默认 0.001 = 1mm）
    :param max_iterations: 最大迭代次数
    :param smooth_iterations: 平滑迭代次数
    :param max_workers: 并行线程数
    :param progress_callback: 进度回调 (current, total, name)
    :param cancel_callback: 取消检查回调
    :param failures: 可选的失败收集列表；单个 outfit 失败只记录并跳过，
                     不中断整批（结构同 start_batch_process_for_target）。
    :return: True 表示流水线本身跑完了（可能有个别 outfit 被跳过，见 failures）；
             False 表示出现中断整批的致命错误。
    """
    own_failures: List[Dict[str, str]] = []
    try:
        # 加载 Original Body
        original_body_data = UnifiedMeshIO.load_mesh_as_numpy(original_body_path)
        original_body_verts = np.concatenate(
            [p["verts"] for p in original_body_data["parts"]], axis=0
        )

        # 构建统一的 body faces
        body_faces_list = []
        vert_offset = 0
        for p in original_body_data["parts"]:
            faces = p.get("faces")
            if faces is not None:
                body_faces_list.append(faces + vert_offset)
            vert_offset += len(p["verts"])
        body_faces = (
            np.concatenate(body_faces_list, axis=0) if body_faces_list else None
        )

        total_outfits = len(outfit_file_paths)

        # 初始化 outfit_config_manager
        config_mgr = OutfitConfigManager(root_dir)

        # 初始化 outfit_index
        index = OutfitIndexManager(root_dir, output_directory)
        index.load()

        pf_output_folder_rel = os.path.relpath(
            os.path.join(output_directory, "custom", "penetration_fix"),
            root_dir,
        )

        if max_workers <= 1:
            # 串行处理
            for i, outfit_path in enumerate(outfit_file_paths):
                if cancel_callback is not None and cancel_callback():
                    logger.info("Penetration Fix batch cancelled by user.")
                    break

                outfit_name = os.path.basename(outfit_path)
                if progress_callback:
                    progress_callback(i, total_outfits, outfit_name)

                try:
                    # 加载 outfit
                    outfit_data = UnifiedMeshIO.load_mesh_as_numpy(outfit_path)

                    # 计算 body normals（每个 outfit 复用同一份 body 几何）
                    body_normals = None
                    if body_faces is not None and len(body_faces) > 0:
                        try:
                            v = original_body_verts
                            f = body_faces
                            v0 = v[f[:, 0]]
                            v1 = v[f[:, 1]]
                            v2 = v[f[:, 2]]
                            face_normals = np.cross(v1 - v0, v2 - v0)
                            fn_norms = np.linalg.norm(face_normals, axis=1, keepdims=True)
                            fn_norms = np.maximum(fn_norms, 1e-8)
                            face_normals = face_normals / fn_norms
                            body_normals = np.zeros_like(v)
                            np.add.at(body_normals, f[:, 0], face_normals)
                            np.add.at(body_normals, f[:, 1], face_normals)
                            np.add.at(body_normals, f[:, 2], face_normals)
                            vn_norms = np.linalg.norm(body_normals, axis=1, keepdims=True)
                            vn_norms = np.maximum(vn_norms, 1e-8)
                            body_normals = body_normals / vn_norms
                        except Exception as _e:
                            logger.warning(f"Failed to compute body normals: {_e}")

                    if body_normals is None:
                        body_normals = np.zeros_like(original_body_verts)
                        body_normals[:, 1] = 1.0

                    # 应用 Penetration Fix
                    resolved_verts = resolve_penetration_for_parts(
                        body_verts=original_body_verts,
                        body_normals=body_normals,
                        parts_list=[
                            {"verts": outfit_data["parts"][j]["verts"],
                             "faces": outfit_data["parts"][j].get("faces")}
                            for j in range(len(outfit_data["parts"]))
                        ],
                        push_offset=push_offset,
                        max_iterations=max_iterations,
                        smooth_iterations=smooth_iterations,
                    )

                    # 写回结果
                    for j, resolved in enumerate(resolved_verts):
                        outfit_data["parts"][j]["verts"] = resolved

                    # 构建输出路径
                    out_file_path = build_penetration_fix_output_path(
                        output_directory, outfit_root_dir, outfit_path
                    )
                    os.makedirs(os.path.dirname(out_file_path), exist_ok=True)
                    UnifiedMeshIO.save_as_obj(outfit_data, out_file_path)

                    # 删除同名的 .pac 文件
                    pac_candidate = out_file_path.rsplit(".", 1)[0] + ".pac"
                    if os.path.isfile(pac_candidate):
                        try:
                            os.remove(pac_candidate)
                        except Exception:
                            pass

                    # 更新 outfit_index
                    try:
                        original_outfit_rel = os.path.relpath(outfit_path, outfit_root_dir)
                        exported_file_rel = os.path.relpath(out_file_path, root_dir)
                        index.add_outfit_file(original_outfit_rel, exported_file_rel)
                    except Exception:
                        pass

                    # 更新 outfit_config
                    try:
                        outfit_mod_path = os.path.relpath(outfit_path, outfit_root_dir)
                        exported_file_rel_for_config = os.path.relpath(out_file_path, root_dir)
                        config_mgr.save_outfit_slider(
                            char_id=char_id,
                            outfit_mod_path=outfit_mod_path,
                            slider_id="penetration_fix",
                            slider_info={
                                "name": "Penetration Fix",
                                "path": exported_file_rel_for_config,
                            },
                        )
                    except Exception as _e:
                        logger.warning(f"Failed to update outfit_config: {_e}")
                except Exception as e:
                    # 单个 outfit 失败：记录 + 跳过，继续下一个
                    own_failures.append(
                        _format_outfit_failure(outfit_path, outfit_root_dir, e)
                    )
                    continue

            # 保存 outfit_index
            try:
                index.save()
            except Exception:
                pass

        else:
            # 并行处理
            parallel_ctx = {
                "original_body_verts": original_body_verts,
                "body_faces": body_faces,
                "output_directory": output_directory,
                "char_id": char_id,
                "outfit_root_dir": outfit_root_dir,
                "push_offset": push_offset,
                "max_iterations": max_iterations,
                "smooth_iterations": smooth_iterations,
            }

            cancelled = False

            with ProcessPoolExecutor(max_workers=max_workers) as executor:
                futures = {
                    executor.submit(_penetration_fix_outfit_worker, op, parallel_ctx): op
                    for op in outfit_file_paths
                }

                completed = 0
                for fut in as_completed(futures):
                    if not cancelled and cancel_callback is not None and cancel_callback():
                        cancelled = True
                        logger.info("Penetration Fix batch cancelled by user.")

                    try:
                        result = fut.result()
                    except Exception as e:
                        # 单个 outfit 失败：记录并跳过，不影响其它文件
                        own_failures.append(
                            _format_outfit_failure(futures[fut], outfit_root_dir, e)
                        )
                        continue

                    outfit_name = result.get("outfit_name", "")
                    original_outfit_rel = result.get("original_outfit_rel", "")
                    exported_file_path = result.get("exported_file_path", "")
                    exported_file_rel = result.get("exported_file_rel", "")

                    completed += 1
                    if progress_callback:
                        try:
                            progress_callback(completed - 1, total_outfits, outfit_name)
                        except Exception:
                            pass

                    # 更新 outfit_index
                    if original_outfit_rel and exported_file_rel:
                        try:
                            index.add_outfit_file(original_outfit_rel, exported_file_rel)
                        except Exception:
                            pass

                    # 更新 outfit_config
                    if original_outfit_rel and exported_file_path:
                        try:
                            exported_file_rel_for_config = os.path.relpath(
                                exported_file_path, root_dir
                            )
                            config_mgr.save_outfit_slider(
                                char_id=char_id,
                                outfit_mod_path=original_outfit_rel,
                                slider_id="penetration_fix",
                                slider_info={
                                    "name": "Penetration Fix",
                                    "path": exported_file_rel_for_config,
                                },
                            )
                        except Exception as _e:
                            logger.warning(f"Failed to update outfit_config: {_e}")

            # 保存 outfit_index
            try:
                index.save()
            except Exception:
                pass

        # 汇总本次调用的失败清单（单个 outfit 失败不会中断整批）
        if failures is not None:
            failures.extend(own_failures)
        if own_failures:
            logger.warning(
                "%d outfit(s) failed Penetration Fix and were skipped: %s",
                len(own_failures),
                "; ".join(f.get("outfit", "?") for f in own_failures),
            )

        return True

    except Exception as e:
        logger.error(
            "Critical error in Penetration Fix batch pipeline: %s", e, exc_info=True
        )
        if failures is not None:
            failures.extend(own_failures)
        return False
