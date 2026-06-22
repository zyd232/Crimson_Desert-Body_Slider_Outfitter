"""
Body Slider Outfitter - Outfit 完成状态刷新后台工作器

在后台线程中批量判断 outfit 的"已完成"状态，
避免切换 Target Body 时阻塞主界面。

行为：
- 一次性计算所有 outfit 的完成状态，然后通过 batch_result 信号返回。
- 支持 cancel()：在下一次迭代中尽早退出。
"""

import os
import sys
import traceback
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import QObject, pyqtSignal


class OutfitRefreshWorker(QObject):
    """
    在后台线程中运行，遍历 outfit 路径列表，
    对每个 outfit 判断是否已完成，通过批量信号返回结果。
    """

    # 批量返回结果: List[(path, is_completed, exported_path)]
    batch_result = pyqtSignal(list)
    # 全部完成
    finished = pyqtSignal()
    # 发生错误
    error = pyqtSignal(str)

    def __init__(
        self,
        root_dir: str,
        exported_root_dir: str,
        outfit_index: Dict[str, Any],
        active_target_body_path: Optional[str],
        target_body_root_dir: Optional[str],
    ):
        super().__init__()
        self.root_dir = os.path.abspath(root_dir)
        self.exported_root_dir = (
            os.path.abspath(exported_root_dir) if exported_root_dir else None
        )
        self.outfit_index = outfit_index or {}
        self.active_target_body_path = (
            os.path.abspath(active_target_body_path) if active_target_body_path else None
        )
        self.target_body_root_dir = (
            os.path.abspath(target_body_root_dir) if target_body_root_dir else None
        )
        self.paths: List[str] = []
        self._cancelled: bool = False

    def set_paths(self, paths: List[str]):
        self.paths = paths

    def cancel(self):
        """
        标记取消请求。后台循环会在下一次迭代中尽早退出。
        """
        self._cancelled = True

    def run(self):
        try:
            results: List[Tuple[str, bool, str]] = []

            for p in self.paths:
                if self._cancelled:
                    # 取消：不发送 batch_result，直接返回
                    return
                exported = self._find_exported_file(p)
                is_completed = exported is not None
                results.append((p, is_completed, exported or ""))

            if not self._cancelled and results:
                self.batch_result.emit(results)

            if not self._cancelled:
                self.finished.emit()
        except Exception as e:
            tb_text = "".join(traceback.format_exception(*sys.exc_info()))
            # 在后台线程中写入错误日志
            try:
                from core.error_handler import write_thread_error_report
                write_thread_error_report(
                    root_dir=self.root_dir,
                    error_message=f"OutfitRefreshWorker error: {e}",
                    tb_text=tb_text,
                    prefix="refresh_error",
                )
            except Exception:
                pass
            # 通过信号通知主线程
            self.error.emit(str(e))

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

    def _find_exported_file(self, original_path: str) -> Optional[str]:
        if not self.exported_root_dir or not original_path:
            return None

        try:
            orig_rel = os.path.relpath(original_path, self.root_dir).replace("\\", "/")
            exported_rels = self.outfit_index.get(orig_rel)
            if exported_rels:
                # 优先匹配当前激活的 target body
                if self.active_target_body_path:
                    for rel in exported_rels:
                        abs_p = os.path.join(self.exported_root_dir, rel)
                        target_name = os.path.splitext(
                            os.path.basename(self.active_target_body_path)
                        )[0]
                        if target_name in rel:
                            found = self._find_file_flexible(abs_p)
                            if found:
                                return found

                # 否则取第一个存在的
                for rel in exported_rels:
                    abs_p = os.path.join(self.exported_root_dir, rel)
                    found = self._find_file_flexible(abs_p)
                    if found:
                        return found
        except Exception:
            pass

        # 兜底：通过 orchestrator 计算期望路径
        if self.active_target_body_path and self.target_body_root_dir:
            try:
                from core.orchestrator import build_output_path_for_target

                expected = build_output_path_for_target(
                    self.exported_root_dir,
                    self.active_target_body_path,
                    self.target_body_root_dir,
                    self.root_dir,
                    original_path,
                )
                found = self._find_file_flexible(expected)
                if found:
                    return found
            except Exception:
                return None

        return None