"""
Body Slider Outfitter - Outfit Queue 文件树

基于通用 FileTree，定制 Outfit Queue 的文件树行为：
- 文件图标: 👕
- 启用拖拽，自动将拖入的文件/文件夹复制到 original_outfit
- 支持 exported_outfit_dir，用于标记已完成的 outfit
- 支持按当前激活 Target Body 判断“已完成”状态
"""

from typing import Any, List, Optional

from .file_tree import FileTree


class OutfitQueueTree(FileTree):
    """
    Outfit Queue 专用文件树。
    拖拽行为由 FileTree 统一处理（auto_copy_on_drop=True）。
    """

    def __init__(
        self,
        root_dir: str,
        exported_outfit_dir: Optional[str] = None,
        active_target_body_path: Optional[str] = None,
        target_body_root_dir: Optional[str] = None,
        T: Optional[Any] = None,
        max_workers: int = 0,
        char_id: Optional[str] = None,
    ):
        super().__init__(
            root_dir=root_dir,
            header_label=T.get("group_outfit_queue", "Outfit Queue") if T else "Outfit Queue",
            file_icon="👕",
            allowed_extensions=(".obj", ".pac"),
            enable_drop=True,
            auto_copy_on_drop=True,
            exported_root_dir=exported_outfit_dir,
            active_target_body_path=active_target_body_path,
            target_body_root_dir=target_body_root_dir,
            T=T,
            max_workers=max_workers,
            char_id=char_id,
        )

    def set_char_id(self, char_id: str):
        """Update character ID for PF badge."""
        super().set_char_id(char_id)

    def set_active_target_body_path(self, path: Optional[str]):
        """
        设置当前用于“已完成”判断的激活 Target Body 路径。
        通常在 Target Body 激活状态变化时调用，随后调用 refresh()。
        """
        super().set_active_target_body_path(path)

    def set_selected_target_bodies_paths(self, paths: List[str]):
        """
        设置当前被勾选的 Target Body 路径列表，
        用于 Revert to Origin 时按多个 Target Body 计算要删除的路径。
        """
        super().set_selected_target_bodies_paths(paths)

    def set_exported_outfit_dir(self, exported_outfit_dir: Optional[str]):
        """设置导出目录（用于角色切换）"""
        super().set_exported_root_dir(exported_outfit_dir)

    def refresh_queue(self):
        """刷新队列（用于角色切换后刷新）"""
        self.refresh()

    def refresh_items_completed(self, paths: List[str]):
        """
        局部刷新：仅更新指定 outfit 路径的"已完成"状态。
        用于 Process for Active Item / 批处理完成 / Revert 后的高效刷新。
        """
        super().refresh_items_completed(paths)

