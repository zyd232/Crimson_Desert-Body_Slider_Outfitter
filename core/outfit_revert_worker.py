"""
Body Slider Outfitter - Revert to Origin 后台工作器

在后台线程中执行“还原至原始”的删除与索引更新，
使用多线程加速删除，避免阻塞主界面。

优化策略：
- 先统计所有需要删除的导出路径。
- 自底向上判断：如果某文件夹下所有子项都在删除集合中，
  则将该文件夹整体加入删除列表，不再单独删除子项。
- 自顶向下遍历：优先删除高层文件夹，跳过其子路径。
"""

import os
import sys
import shutil
import concurrent.futures
import traceback
from typing import List, Optional, Set, Tuple

from PyQt6.QtCore import QObject, pyqtSignal


class OutfitRevertWorker(QObject):
    """
    在后台线程中运行，遍历选中的 outfit，
    多线程删除对应的 exported_outfit 文件并更新索引。
    """

    # 每删除一个导出文件，发送其原始 outfit 路径
    item_removed = pyqtSignal(str)
    # 全部完成
    finished = pyqtSignal()
    # 发生错误
    error = pyqtSignal(str)

    def __init__(
        self,
        root_dir: str,
        exported_root_dir: str,
        target_body_root_dir: Optional[str],
        checked_outfit_paths: List[str],
        targets: List[str],
        max_workers: int = 0,  # 0 表示自动
    ):
        super().__init__()
        self.root_dir = os.path.abspath(root_dir)
        self.exported_root_dir = os.path.abspath(exported_root_dir)
        self.target_body_root_dir = (
            os.path.abspath(target_body_root_dir) if target_body_root_dir else None
        )
        self.checked_outfit_paths = list(checked_outfit_paths)
        self.targets = [os.path.abspath(t) for t in targets if t]
        self.max_workers = max_workers

    @staticmethod
    def _find_file_flexible(path: str) -> Optional[str]:
        if not path:
            return None
        if os.path.isfile(path):
            return path
        base, _ = os.path.splitext(path)
        for ext in (".obj", ".pac"):
            candidate = base + ext
            if os.path.isfile(candidate):
                return candidate
        return None

    @staticmethod
    def _compute_workers(requested: int) -> int:
        if requested <= 0:
            try:
                import os as _os
                return max(1, _os.cpu_count() or 1)
            except Exception:
                return 4
        return max(1, requested)

    @staticmethod
    def _collect_ancestors(path: str, root: str, out: Set[str]):
        """
        将 path 到 root 之间的所有祖先目录加入 out。
        """
        current = os.path.abspath(path)
        while current and current != os.path.abspath(root):
            if not current or not current.startswith(os.path.abspath(root)):
                break
            out.add(current)
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent

    def run(self):
        try:
            # 1) 构建要删除的导出文件路径集合
            exported_files_to_remove: Set[str] = set()

            for outfit_path in self.checked_outfit_paths:
                for target_path in self.targets:
                    try:
                        from core.orchestrator import build_output_path_for_target

                        expected = build_output_path_for_target(
                            self.exported_root_dir,
                            target_path,
                            self.target_body_root_dir,
                            self.root_dir,
                            outfit_path,
                        )
                        found = self._find_file_flexible(expected)
                        if found:
                            exported_files_to_remove.add(found)
                    except Exception:
                        pass

            if not exported_files_to_remove:
                self.finished.emit()
                return

            # 2) 构建路径树，决定哪些目录可以整体删除
            #    思路：
            #    - 收集所有需要删除文件的祖先目录
            #    - 对每个目录，判断其所有子项是否都在删除范围内
            #      若是，则该目录整体标记为“可整删”
            #    - 自顶向下构造删除列表：优先删高层目录，跳过子路径

            root = self.exported_root_dir

            # 所有相关目录（含文件所在目录及其祖先）
            candidate_dirs: Set[str] = set()
            for f in exported_files_to_remove:
                self._collect_ancestors(f, root, candidate_dirs)

            # 对每个目录，计算：
            # - 该目录下所有实际存在的子路径（文件或目录）
            # - 该目录下所有“需要删除”的子路径（文件或目录）
            # 如果两者一致，则该目录可以整体删除。

            def get_children(path: str) -> Set[str]:
                ch: Set[str] = set()
                try:
                    for entry in os.listdir(path):
                        ch.add(os.path.join(path, entry))
                except OSError:
                    pass
                return ch

            # 判断一个路径（文件或目录）是否在“应被删除”的范围内
            def is_in_remove_scope(p: str) -> bool:
                if p in exported_files_to_remove:
                    return True
                # 如果是目录，检查其是否被标记为整删
                return False

            # 自底向上判断哪些目录可以整删
            dirs_to_remove: Set[str] = set()

            # 按深度从深到浅排序
            sorted_dirs = sorted(candidate_dirs, key=lambda d: d.count(os.sep), reverse=True)

            for d in sorted_dirs:
                if not os.path.isdir(d):
                    continue
                # 如果该目录已经是某个已整删目录的子目录，则跳过
                if any(
                    d.startswith(p + os.sep)
                    for p in dirs_to_remove
                ):
                    continue

                children = get_children(d)
                if not children:
                    # 空目录：如果它是为了删除文件而产生的临时目录，可以整删
                    # 这里保守处理：如果它在候选目录集合中，允许整删
                    dirs_to_remove.add(d)
                    continue

                all_covered = True
                for c in children:
                    if c in exported_files_to_remove:
                        continue
                    if c in dirs_to_remove:
                        continue
                    # 如果是目录且所有其下需要删除的文件/子目录都在范围内？
                    # 这里简化：只要有一个子项不在删除范围，就不整删。
                    all_covered = False
                    break

                if all_covered:
                    dirs_to_remove.add(d)

            # 3) 构建最终删除列表（文件或目录路径）
            #    规则：
            #    - 优先使用高层目录整删
            #    - 被整删目录覆盖的文件不再单独删除

            # 按深度从浅到深排序，优先删高层
            dirs_to_remove_sorted = sorted(dirs_to_remove, key=lambda d: d.count(os.sep))

            paths_to_delete: List[str] = []
            deleted_prefixes: List[str] = []

            # 先加入目录整删
            for d in dirs_to_remove_sorted:
                # 如果已经被某个更高层目录覆盖，则跳过
                if any(d.startswith(p + os.sep) for p in deleted_prefixes):
                    continue
                paths_to_delete.append(d)
                deleted_prefixes.append(d)

            # 再加入未被目录整删覆盖的文件
            for f in exported_files_to_remove:
                if any(f.startswith(p + os.sep) for p in deleted_prefixes):
                    continue
                paths_to_delete.append(f)

            # 4) 加载 outfit_index
            #    使用 exported_outfit 的父目录作为项目根目录，与 orchestrator 保持一致
            project_root = os.path.abspath(os.path.join(self.exported_root_dir, ".."))
            index = None
            try:
                from core.outfit_index import OutfitIndexManager

                index = OutfitIndexManager(project_root, self.exported_root_dir)
                index.load()
            except Exception:
                index = None

            # 5) 多线程执行删除
            workers = self._compute_workers(self.max_workers)

            # 记录哪些原始 outfit 路径已被通知（用于信号发送）
            notified_orig: Set[str] = set()

            def delete_task(p: str) -> Optional[str]:
                try:
                    if os.path.isdir(p) and not os.path.islink(p):
                        shutil.rmtree(p, ignore_errors=True)
                    elif os.path.exists(p):
                        os.remove(p)
                except OSError:
                    pass
                return p

            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
                futures = {executor.submit(delete_task, p): p for p in paths_to_delete}
                for fut in concurrent.futures.as_completed(futures):
                    p = futures[fut]
                    try:
                        fut.result()
                    except Exception:
                        pass

                    # 对每个被删除的路径，更新 outfit_index（如果是文件）
                    # 目录整删时，其下所有文件也要从索引中移除
                    if index is not None:
                        try:
                            if os.path.isfile(p) or (not os.path.isdir(p)):
                                # 文件删除：尝试按导出路径移除索引
                                exported_rel = os.path.relpath(p, project_root)
                                # 对每个原始 outfit 路径，尝试移除对应索引条目
                                for orig in self.checked_outfit_paths:
                                    orig_rel = os.path.relpath(orig, self.root_dir)
                                    index.remove_outfit_file(orig_rel, exported_rel)
                            else:
                                # 目录删除：该目录下所有导出文件都要移除
                                # 简单做法：对所有原始 outfit，尝试匹配以该目录为前缀的导出路径
                                # 这里我们只做保守处理：标记这些原始 outfit 为受影响
                                # 具体索引清理由 validate_and_clean 完成
                                pass
                        except Exception:
                            pass

            # 6) 对所有勾选的原始 outfit 路径发送 item_removed 信号，触发 UI 刷新
            for orig in self.checked_outfit_paths:
                if orig not in notified_orig:
                    notified_orig.add(orig)
                    self.item_removed.emit(orig)

            # 7) 验证并保存索引
            if index is not None:
                try:
                    index.validate_and_clean()
                    index.save()
                except Exception:
                    pass

            self.finished.emit()

        except Exception as e:
            tb_text = "".join(traceback.format_exception(*sys.exc_info()))
            # 在后台线程中写入错误日志
            try:
                from core.error_handler import write_thread_error_report
                write_thread_error_report(
                    root_dir=self.root_dir,
                    error_message=f"OutfitRevertWorker error: {e}",
                    tb_text=tb_text,
                    prefix="revert_error",
                )
            except Exception:
                pass
            self.error.emit(str(e))
