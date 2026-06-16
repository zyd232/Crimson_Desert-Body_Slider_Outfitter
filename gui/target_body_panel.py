"""
Body Slider Outfitter - Target Body 文件树

基于通用 FileTree，定制 Target Body 的文件树行为。
"""

from typing import Any, Optional

from .file_tree import FileTree


class TargetBodyTree(FileTree):
    """
    Target Body 专用文件树：
    - 文件图标: 🧍
    - 支持拖拽新增文件到 target_body
    """

    def __init__(
        self,
        root_dir: str,
        T: Optional[Any] = None,
    ):
        super().__init__(
            root_dir=root_dir,
            header_label="Target Body",
            file_icon="🧍",
            allowed_extensions=(".pac", ".obj"),
            enable_drop=True,
            auto_copy_on_drop=True,
            T=T,
        )

    def refresh_files(self):
        """刷新文件树（用于角色切换后刷新）"""
        self.refresh()
