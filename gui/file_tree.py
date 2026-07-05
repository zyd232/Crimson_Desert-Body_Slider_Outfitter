"""
Body Slider Outfitter - FileTree 通用文件树组件模块

职责：
- 提供通用的文件树控件 FileTree，支持勾选、拖拽、异步刷新、已完成状态标记等。
- NoElideItemDelegate 用于禁止文本省略。
- 样式全部从 gui.styles 导入，不内联 QSS。
"""

import json
import os
import shutil
from typing import Any, Callable, List, Optional, Set

from PyQt6.QtCore import (
    QElapsedTimer,
    QEvent,
    QObject,
    pyqtSignal,
    QPropertyAnimation,
    QEasingCurve,
    QThread,
    QTimer,
    Qt,
)
from PyQt6.QtGui import (
    QColor,
    QDragMoveEvent,
    QDropEvent,
    QMouseEvent,
    QFont,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHeaderView,
    QLayoutItem,
    QMessageBox,
    QScrollArea,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QWidget,
)

from .styles import (
    BTN_TREE_CONTROL_STYLE,
    BTN_REFRESH_STYLE,
    BTN_REVERT_STYLE,
    BTN_SELECT_ALL_STYLE,
    BTN_DESELECT_ALL_STYLE,
    QUEUE_REFRESH_OVERLAY_STYLE,
    QUEUE_REFRESH_LABEL_STYLE,
)

# Note: LoadingAnimationWidget is imported lazily inside _show_tree_loading_overlay
# to avoid circular imports with components.py


# ==========================================
# 0. NoElideItemDelegate
# ==========================================

class NoElideItemDelegate(QStyledItemDelegate):
    """禁止 QTreeWidget 文本省略的代理。"""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.textElideMode = Qt.TextElideMode.ElideNone


# ==========================================


# 1. FileTree (通用文件树组件)
# ==========================================

class FileTree(QWidget):
    selected_files_changed = pyqtSignal(list)
    activated_file_changed = pyqtSignal(str)
    deactivated_file_changed = pyqtSignal(str)
    refresh_completed = pyqtSignal()

    def __init__(
        self,
        root_dir: str,
        header_label: str = "",
        file_icon: str = "📄",
        allowed_extensions: tuple = (".obj", ".pac"),
        enable_drop: bool = False,
        auto_copy_on_drop: bool = False,
        on_drop_handler: Optional[Callable[[str], None]] = None,
        exported_root_dir: Optional[str] = None,
        active_target_body_path: Optional[str] = None,
        target_body_root_dir: Optional[str] = None,
        T: Optional[Any] = None,
        max_workers: int = 0,
        char_id: Optional[str] = None,
    ):
        super().__init__()
        self.char_id = char_id
        self.root_dir = os.path.abspath(root_dir)
        self.header_label = header_label
        self.file_icon = file_icon
        self.allowed_extensions = tuple(e.lower() for e in allowed_extensions)
        self.enable_drop = enable_drop
        self.auto_copy_on_drop = auto_copy_on_drop
        self.on_drop_handler = on_drop_handler
        self.max_workers = max_workers
        self.exported_root_dir = os.path.abspath(exported_root_dir) if exported_root_dir else None
        # exported_root_dir = {project_root}/exported_outfit/{char_id}/
        # 向上走两级：{char_id}/ -> exported_outfit/ -> project_root
        self.project_root = os.path.abspath(os.path.join(self.exported_root_dir, "..", "..")) if self.exported_root_dir else None
        self.active_target_body_path = (
            os.path.abspath(active_target_body_path) if active_target_body_path else None
        )
        self.selected_target_bodies_paths: List[str] = []
        self.target_body_root_dir = (
            os.path.abspath(target_body_root_dir) if target_body_root_dir else None
        )
        self._file_set: Set[str] = set()
        self._current_activated_load_path: Optional[str] = None
        self.T = T

        os.makedirs(self.root_dir, exist_ok=True)
        self._outfit_index = self._load_outfit_index()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(4, 4, 4, 2)
        toolbar.setSpacing(4)

        btn_expand = QPushButton("+")
        btn_expand.setObjectName("btn_tree_control")
        btn_expand.setStyleSheet(BTN_TREE_CONTROL_STYLE)
        btn_expand.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_expand.setFixedSize(18, 18)

        btn_collapse = QPushButton("-")
        btn_collapse.setObjectName("btn_tree_control")
        btn_collapse.setStyleSheet(BTN_TREE_CONTROL_STYLE)
        btn_collapse.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_collapse.setFixedSize(18, 18)

        btn_refresh = QPushButton("⟳")
        btn_refresh.setObjectName("btn_refresh")
        btn_refresh.setStyleSheet(BTN_REFRESH_STYLE)
        btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_refresh.setFixedSize(18, 18)

        btn_select_all = QPushButton("☑")
        btn_select_all.setObjectName("btn_select_all")
        btn_select_all.setStyleSheet(BTN_SELECT_ALL_STYLE)
        btn_select_all.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_select_all.setFixedSize(18, 18)

        btn_deselect_all = QPushButton("☐")
        btn_deselect_all.setObjectName("btn_deselect_all")
        btn_deselect_all.setStyleSheet(BTN_DESELECT_ALL_STYLE)
        btn_deselect_all.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_deselect_all.setFixedSize(18, 18)

        btn_revert: Optional[QPushButton] = None
        if self.exported_root_dir and T:
            btn_revert = QPushButton(T["btn_revert"])
            btn_revert.setObjectName("btn_revert")
            btn_revert.setStyleSheet(BTN_REVERT_STYLE)
            btn_revert.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_revert.setToolTip(T["tooltip_revert"])
        self.btn_revert = btn_revert

        toolbar.addWidget(btn_expand)
        toolbar.addWidget(btn_collapse)
        toolbar.addWidget(btn_refresh)
        toolbar.addWidget(btn_select_all)
        toolbar.addWidget(btn_deselect_all)
        if btn_revert:
            toolbar.addWidget(btn_revert)
        toolbar.addStretch(1)

        if T:
            btn_expand.setToolTip(T["tooltip_expand_all"])
            btn_collapse.setToolTip(T["tooltip_collapse_all"])
            btn_refresh.setToolTip(T["tooltip_refresh"])
            btn_select_all.setToolTip(T["tooltip_select_all"])
            btn_deselect_all.setToolTip(T["tooltip_deselect_all"])

        self.btn_expand = btn_expand
        self.btn_collapse = btn_collapse
        self.btn_refresh = btn_refresh
        self.btn_select_all = btn_select_all
        self.btn_deselect_all = btn_deselect_all

        self._tree = QTreeWidget()
        if self.header_label:
            self._tree.setHeaderLabel(self.header_label)
        self._tree.setHeaderHidden(True)
        self._tree.setItemsExpandable(True)
        self._tree.setExpandsOnDoubleClick(True)
        self._tree.setIndentation(16)
        self._tree.setSelectionMode(self._tree.SelectionMode.ExtendedSelection)
        self._tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._tree.setItemDelegate(NoElideItemDelegate(self._tree))
        self._tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self._tree.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._tree.viewport().installEventFilter(self)

        if self.enable_drop:
            self._tree.setAcceptDrops(True)
            self._tree.setDragDropMode(self._tree.DragDropMode.DropOnly)

        self._resize_debounce_timer = QTimer(self)
        self._resize_debounce_timer.setSingleShot(True)
        self._resize_debounce_timer.setInterval(100)
        self._resize_debounce_timer.timeout.connect(self._ensure_column_width)

        self._tree.itemChanged.connect(self._on_item_changed)
        self._tree.itemSelectionChanged.connect(self._on_item_selection_changed)
        self._tree.itemExpanded.connect(self._on_item_expanded_or_collapsed)
        self._tree.itemCollapsed.connect(self._on_item_expanded_or_collapsed)

        btn_expand.clicked.connect(self._tree.expandAll)
        btn_collapse.clicked.connect(self._tree.collapseAll)
        btn_refresh.clicked.connect(self.refresh_and_async_update)
        btn_select_all.clicked.connect(self.select_all)
        btn_deselect_all.clicked.connect(self.deselect_all)
        if btn_revert:
            btn_revert.clicked.connect(self.revert_checked_to_origin)

        layout.addLayout(toolbar)
        layout.addWidget(self._tree, stretch=1)

        self._build_tree()
        self._tree.expandAll()
        QTimer.singleShot(200, self._ensure_column_width)
        QTimer.singleShot(600, self._ensure_column_width)

        self._refresh_thread: Optional[QThread] = None
        self._refresh_worker = None
        self._refresh_overlay: Optional[QWidget] = None
        self._refresh_id: int = 0

    # ---- Event overrides ----

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_resize_debounce_timer"):
            self._resize_debounce_timer.start()
        if hasattr(self, "_refresh_overlay"):
            QTimer.singleShot(50, self._resize_refresh_overlay)

    def _on_item_expanded_or_collapsed(self, _item):
        self._resize_debounce_timer.start()

    def eventFilter(self, obj, event):
        tree = self._tree
        if tree and obj is tree.viewport() and event.type() == QEvent.Type.Resize:
            self._resize_debounce_timer.start()
        return super().eventFilter(obj, event)

    # ---- Column width management ----

    def _ensure_column_width(self):
        tree = self._tree
        if not tree or not tree.isVisible():
            return
        viewport_width = tree.viewport().width()
        min_required = 0
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            min_required = max(min_required, self._item_minimum_width(item))
            min_required = self._update_min_width_recursive(item, min_required)
        final_width = max(viewport_width, min_required, 300)
        tree.setColumnWidth(0, final_width)

    def _update_min_width_recursive(self, item: QTreeWidgetItem, min_required: int) -> int:
        for i in range(item.childCount()):
            child = item.child(i)
            min_required = max(min_required, self._item_minimum_width(child))
            min_required = self._update_min_width_recursive(child, min_required)
        return min_required

    def _item_minimum_width(self, item: QTreeWidgetItem) -> int:
        tree = self._tree
        depth = 0
        parent = item.parent()
        while isinstance(parent, QTreeWidgetItem):
            depth += 1
            parent = parent.parent()
        indent_width = depth * tree.indentation()
        text_width = tree.fontMetrics().horizontalAdvance(item.text(0))
        return indent_width + text_width + 56

    # ---- Drag & Drop ----

    def dragEnterEvent(self, event):
        if self.enable_drop and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent):
        if self.enable_drop and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent):
        if not (self.enable_drop and event.mimeData().hasUrls()):
            super().dropEvent(event)
            return
        event.acceptProposedAction()
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if not os.path.exists(path):
                continue
            if self.on_drop_handler:
                self.on_drop_handler(path)
            elif self.auto_copy_on_drop:
                self._copy_drop_to_root(path)
        if self.auto_copy_on_drop:
            self.refresh()

    def _copy_drop_to_root(self, path: str):
        if os.path.isfile(path):
            if any(path.lower().endswith(ext) for ext in self.allowed_extensions):
                dst = os.path.join(self.root_dir, os.path.basename(path))
                if path != dst:
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copy2(path, dst)
        elif os.path.isdir(path):
            dst = os.path.join(self.root_dir, os.path.basename(path))
            if not os.path.exists(dst):
                shutil.copytree(path, dst)

    # ---- Outfit index & exported file lookup ----

    def _load_outfit_index(self) -> dict:
        if not self.exported_root_dir:
            return {}
        try:
            index_path = os.path.join(self.exported_root_dir, "outfit_index.json")
            if not os.path.exists(index_path):
                return {}
            with open(index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                outfits = data.get("outfits")
                if isinstance(outfits, dict):
                    return outfits
        except Exception:
            pass
        return {}

    def set_active_target_body_path(self, path: Optional[str]):
        self.active_target_body_path = os.path.abspath(path) if path else None

    def set_selected_target_bodies_paths(self, paths: List[str]):
        self.selected_target_bodies_paths = [os.path.abspath(p) for p in paths if p]

    def is_file_completed(self, original_path: str) -> bool:
        return self._find_exported_file(original_path) is not None

    @staticmethod
    def _find_file_flexible(path: str) -> Optional[str]:
        """
        灵活查找文件：只考虑文件名（不考虑格式后缀），
        优先读取 .obj，然后 .pac。
        """
        if not path:
            return None
        if os.path.isfile(path):
            return path
        base, _ = os.path.splitext(path)
        # 优先 .obj（变形导出结果），然后 .pac（原始格式）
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
            exported_rels = self._outfit_index.get(orig_rel)
            if exported_rels:
                # exported_rels 中的路径是相对于 project_root 的（如 exported_outfit/damiane/...）
                base = self.project_root if self.project_root else self.exported_root_dir
                if self.active_target_body_path:
                    for rel in exported_rels:
                        abs_p = os.path.join(base, rel)
                        target_name = os.path.splitext(os.path.basename(self.active_target_body_path))[0]
                        if target_name in rel:
                            found = self._find_file_flexible(abs_p)
                            if found:
                                return found
                for rel in exported_rels:
                    abs_p = os.path.join(base, rel)
                    found = self._find_file_flexible(abs_p)
                    if found:
                        return found
        except Exception:
            pass
        if self.active_target_body_path and self.target_body_root_dir:
            try:
                from core.orchestrator import build_output_path_for_target
                expected = build_output_path_for_target(
                    self.exported_root_dir, self.active_target_body_path,
                    self.target_body_root_dir, self.root_dir, original_path,
                )
                found = self._find_file_flexible(expected)
                if found:
                    return found
            except Exception:
                return None
        return None

    # ---- Tree building ----

    def _apply_completed_style(self, item: QTreeWidgetItem, is_completed: bool):
        if is_completed:
            item.setBackground(0, QColor("#1b3b2b"))
            item.setForeground(0, QColor("#a8ffc8"))
        else:
            item.setBackground(0, QColor())
            item.setForeground(0, QColor())


    def _has_pf_config(self, original_path: str) -> bool:
        """Check if outfit has Penetration Fix config entry."""
        if not self.char_id or not self.project_root:
            return False
        try:
            from core.outfit_config_manager import OutfitConfigManager
            mod_path = os.path.relpath(original_path, self.root_dir)
            mgr = OutfitConfigManager(self.project_root)
            slider = mgr.get_outfit_slider(self.char_id, mod_path, "penetration_fix")
            return slider is not None
        except Exception:
            return False


    def _build_file_label(self, entry_name: str, is_completed: bool, has_pf: bool) -> str:
        """Build display label: ✅ [PF] {icon} {name}"""
        parts: List[str] = []
        if is_completed:
            parts.append("✅")
        if has_pf:
            parts.append("[PF]")
        parts.append(self.file_icon)
        parts.append(entry_name)
        return " ".join(parts)

    def _build_tree(self):
        self._tree.clear()
        if not os.path.isdir(self.root_dir):
            return
        dirs = []
        files = []
        for entry in os.listdir(self.root_dir):
            full_path = os.path.join(self.root_dir, entry)
            if os.path.isdir(full_path):
                dirs.append(entry)
            elif any(entry.lower().endswith(ext) for ext in self.allowed_extensions):
                files.append(entry)

        for entry in sorted(dirs):
            full_path = os.path.join(self.root_dir, entry)
            item = QTreeWidgetItem(self._tree, ["📁 " + entry])
            item.setData(0, Qt.ItemDataRole.UserRole, {"type": "dir", "path": full_path})
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Unchecked)
            self._populate_dir(full_path, item)

        for entry in sorted(files):
            full_path = os.path.join(self.root_dir, entry)
            exported = self._find_exported_file(full_path)
            is_completed = exported is not None
            has_pf = self._has_pf_config(full_path)
            label = self._build_file_label(entry, is_completed, has_pf)
            item = QTreeWidgetItem(self._tree, [label])
            item.setData(0, Qt.ItemDataRole.UserRole, {"type": "file", "path": full_path, "exported_path": exported or None, "has_pf": has_pf})
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Unchecked)
            if is_completed:
                self._apply_completed_style(item, True)

    def _populate_dir(self, dir_path: str, parent_item: QTreeWidgetItem):
        try:
            all_entries = os.listdir(dir_path)
        except PermissionError:
            return
        dirs = []
        files = []
        for entry in all_entries:
            full_path = os.path.join(dir_path, entry)
            if os.path.isdir(full_path):
                dirs.append(entry)
            elif any(entry.lower().endswith(ext) for ext in self.allowed_extensions):
                files.append(entry)

        for entry in sorted(dirs):
            full_path = os.path.join(dir_path, entry)
            item = QTreeWidgetItem(parent_item, ["📁 " + entry])
            item.setData(0, Qt.ItemDataRole.UserRole, {"type": "dir", "path": full_path})
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Unchecked)
            self._populate_dir(full_path, item)

        for entry in sorted(files):
            full_path = os.path.join(dir_path, entry)
            exported = self._find_exported_file(full_path)
            is_completed = exported is not None
            has_pf = self._has_pf_config(full_path)
            label = self._build_file_label(entry, is_completed, has_pf)
            item = QTreeWidgetItem(parent_item, [label])
            item.setData(0, Qt.ItemDataRole.UserRole, {"type": "file", "path": full_path, "exported_path": exported or None, "has_pf": has_pf})
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Unchecked)
            if is_completed:
                self._apply_completed_style(item, True)

    # ---- Checkbox change handling ----

    def _on_item_changed(self, item: QTreeWidgetItem, column: int):
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta:
            return
        self._tree.itemChanged.disconnect(self._on_item_changed)
        try:
            check = item.checkState(0)
            if meta["type"] == "dir":
                self._set_children_check_state(item, check)
            self._sync_parent_check_states_up(item)
            self._incremental_update_file_set(item, check)
        finally:
            self._tree.itemChanged.connect(self._on_item_changed)
        QTimer.singleShot(0, lambda: self.selected_files_changed.emit(list(self._file_set)))

    def _set_children_check_state(self, parent: QTreeWidgetItem, state: Qt.CheckState):
        for i in range(parent.childCount()):
            child = parent.child(i)
            child.setCheckState(0, state)
            meta = child.data(0, Qt.ItemDataRole.UserRole)
            if meta and meta["type"] == "dir":
                self._set_children_check_state(child, state)

    def _incremental_update_file_set(self, item: QTreeWidgetItem, check: Qt.CheckState):
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta:
            return
        if meta["type"] == "file":
            if check == Qt.CheckState.Checked:
                self._file_set.add(meta["path"])
            else:
                self._file_set.discard(meta["path"])
        elif meta["type"] == "dir":
            if check == Qt.CheckState.Checked:
                self._add_all_files_in_dir(meta["path"], self._file_set)
            else:
                to_remove: Set[str] = set()
                self._collect_paths_in_dir(meta["path"], to_remove)
                self._file_set -= to_remove

    @staticmethod
    def _add_all_files_in_dir(dir_path: str, out: Set[str]):
        for root, _, files in os.walk(dir_path):
            for f in files:
                out.add(os.path.join(root, f))

    @staticmethod
    def _collect_paths_in_dir(dir_path: str, out: Set[str]):
        for root, _, files in os.walk(dir_path):
            for f in files:
                out.add(os.path.join(root, f))

    def _refresh_file_set(self):
        new_set: Set[str] = set()
        for i in range(self._tree.topLevelItemCount()):
            self._collect_files(self._tree.topLevelItem(i), new_set)
        self._file_set = new_set

    def _collect_files(self, item: QTreeWidgetItem, out: Set[str]):
        if not item:
            return
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta:
            return
        check = item.checkState(0)
        if meta["type"] == "file" and check == Qt.CheckState.Checked:
            out.add(meta["path"])
        elif meta["type"] == "dir" and check == Qt.CheckState.Checked:
            self._collect_all_files_in_dir(meta["path"], out)
        else:
            for i in range(item.childCount()):
                self._collect_files(item.child(i), out)

    @staticmethod
    def _collect_all_files_in_dir(dir_path: str, out: Set[str]):
        for root, _, files in os.walk(dir_path):
            for f in files:
                out.add(os.path.join(root, f))

    def _sync_parent_check_states_up(self, item: QTreeWidgetItem):
        parent = item.parent()
        if not isinstance(parent, QTreeWidgetItem):
            return
        while isinstance(parent, QTreeWidgetItem):
            meta = parent.data(0, Qt.ItemDataRole.UserRole)
            if not meta or meta["type"] != "dir":
                break
            all_checked = True
            for i in range(parent.childCount()):
                child = parent.child(i)
                child_meta = child.data(0, Qt.ItemDataRole.UserRole)
                if not child_meta:
                    all_checked = False
                    break
                if child_meta["type"] == "file":
                    if child.checkState(0) != Qt.CheckState.Checked:
                        all_checked = False
                        break
                elif child_meta["type"] == "dir":
                    if child.checkState(0) != Qt.CheckState.Checked:
                        all_checked = False
                        break
            wanted = Qt.CheckState.Checked if all_checked else Qt.CheckState.Unchecked
            if parent.checkState(0) != wanted:
                parent.setData(0, Qt.ItemDataRole.CheckStateRole, wanted)
            parent = parent.parent()

    # ---- Selection / activation ----

    def _on_item_selection_changed(self):
        selected = self._tree.selectedItems()
        previous_path = self._current_activated_load_path
        if not selected:
            if previous_path:
                self._current_activated_load_path = None
                self.deactivated_file_changed.emit(previous_path)
            return
        item = selected[0]
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta or meta.get("type") != "file":
            if previous_path:
                self._current_activated_load_path = None
                self.deactivated_file_changed.emit(previous_path)
            return
        new_path = meta.get("exported_path") or meta.get("path")
        if previous_path and previous_path != new_path:
            self.deactivated_file_changed.emit(previous_path)
        self._current_activated_load_path = new_path
        self.activated_file_changed.emit(new_path)

    def _collect_checked_paths(self) -> Set[str]:
        out: Set[str] = set()
        for i in range(self._tree.topLevelItemCount()):
            self._collect_files(self._tree.topLevelItem(i), out)
        return out

    def _get_activated_info(self) -> Optional[dict]:
        selected = self._tree.selectedItems()
        if not selected:
            return None
        item = selected[0]
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta or meta.get("type") != "file":
            return None
        original_path = meta.get("path")
        load_path = meta.get("exported_path") or original_path
        return {"original_path": original_path, "load_path": load_path}

    # ---- Refresh ----

    def refresh_items_completed(self, paths: List[str]):
        if not paths:
            return
        path_to_item: dict[str, QTreeWidgetItem] = {}
        for i in range(self._tree.topLevelItemCount()):
            self._index_items(self._tree.topLevelItem(i), path_to_item)
        for p in paths:
            item = path_to_item.get(p)
            if not item:
                continue
            meta = item.data(0, Qt.ItemDataRole.UserRole)
            if not meta or meta.get("type") != "file":
                continue
            exported = self._find_exported_file(p)
            is_completed = exported is not None
            meta["exported_path"] = exported or None
            item.setData(0, Qt.ItemDataRole.UserRole, meta)
            entry_name = os.path.basename(p)
            has_pf = self._has_pf_config(p)
            label = self._build_file_label(entry_name, is_completed, has_pf)
            meta["has_pf"] = has_pf
            item.setData(0, Qt.ItemDataRole.UserRole, meta)
            item.setText(0, label)
            self._apply_completed_style(item, is_completed)
        if self._current_activated_load_path:
            info = self._get_activated_info()
            if info:
                new_load_path = info["load_path"]
                if new_load_path != self._current_activated_load_path:
                    old_path = self._current_activated_load_path
                    self._current_activated_load_path = new_load_path
                    self.deactivated_file_changed.emit(old_path)
                    self.activated_file_changed.emit(new_load_path)

    def set_char_id(self, char_id: str):
        """Update character ID for PF badge state."""
        self.char_id = char_id

    def _cancel_existing_refresh(self):
        worker = getattr(self, "_refresh_worker", None)
        thread = getattr(self, "_refresh_thread", None)
        if worker is not None:
            try:
                worker.cancel()
            except Exception:
                pass
        if getattr(self, "_refresh_overlay", None) is not None:
            try:
                self._refresh_overlay.hide()
            except Exception:
                pass
            try:
                self._refresh_overlay.deleteLater()
            except Exception:
                pass
            self._refresh_overlay = None
        if thread is not None and thread.isRunning():
            try:
                thread.quit()
            except Exception:
                pass
        self._refresh_ctx = None
        self._refresh_thread = None
        self._refresh_worker = None

    def _show_tree_loading_overlay(self, text: Optional[str] = None):
        # Lazy import to avoid circular dependency with components.py
        from .components import LoadingAnimationWidget

        if text is None:
            text = self.T.get("refreshing_queue_text", "Loading...") if self.T else "Loading..."
        overlay = QWidget(self._tree)
        overlay.setObjectName("QueueRefreshOverlay")
        overlay.setStyleSheet(QUEUE_REFRESH_OVERLAY_STYLE)
        overlay.setGeometry(self._tree.rect())
        overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        overlay.show()
        overlay.raise_()
        overlay_layout = QVBoxLayout(overlay)
        overlay_layout.setContentsMargins(0, 0, 0, 0)
        overlay_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        anim = LoadingAnimationWidget(transparent=True)
        overlay_layout.addWidget(anim, alignment=Qt.AlignmentFlag.AlignHCenter)
        label = QLabel(text)
        label.setObjectName("QueueRefreshLabel")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet(QUEUE_REFRESH_LABEL_STYLE)
        overlay_layout.addWidget(label)
        self._refresh_overlay = overlay

    def _resize_refresh_overlay(self):
        if self._refresh_overlay and self._refresh_overlay.isVisible():
            self._refresh_overlay.setGeometry(self._tree.rect())

    def _reload_outfit_index_from_disk(self):
        if not self.project_root:
            return
        try:
            from core.outfit_index import OutfitIndexManager
            mgr = OutfitIndexManager(self.project_root, self.exported_root_dir)
            mgr.load()
            # 在刷新前从文件系统扫描并合并索引，
            # 确保实际存在的导出文件不会因索引遗漏而丢失
            mgr.rebuild_and_merge()
            mgr.save()
            self._outfit_index = mgr.index.get("outfits", {})
        except Exception:
            pass

    def start_async_refresh_for_target_change(self):
        if not self.exported_root_dir:
            return
        self._reload_outfit_index_from_disk()
        all_paths: List[str] = []
        for i in range(self._tree.topLevelItemCount()):
            self._collect_file_paths(self._tree.topLevelItem(i), all_paths)
        if not all_paths:
            return
        self._cancel_existing_refresh()
        self._show_tree_loading_overlay()
        path_to_item: dict[str, QTreeWidgetItem] = {}
        for i in range(self._tree.topLevelItemCount()):
            self._index_items(self._tree.topLevelItem(i), path_to_item)
        thread = QThread()
        thread.setObjectName("OutfitRefreshThread")
        from core.outfit_refresh_worker import OutfitRefreshWorker
        worker = OutfitRefreshWorker(
            root_dir=self.root_dir,
            exported_root_dir=self.exported_root_dir,
            outfit_index=self._outfit_index,
            active_target_body_path=self.active_target_body_path,
            target_body_root_dir=self.target_body_root_dir,
        )
        worker.set_paths(all_paths)
        worker.moveToThread(thread)
        self._refresh_id += 1
        current_refresh_id = self._refresh_id
        self._refresh_ctx = {
            "queue": [], "index": 0, "batch_size": 50,
            "path_to_item": path_to_item, "refresh_id": current_refresh_id,
        }

        def on_batch_result(results: list):
            ctx = getattr(self, "_refresh_ctx", None)
            if ctx is None or ctx.get("refresh_id") != current_refresh_id:
                return
            ctx["queue"].extend(results)
            QTimer.singleShot(0, lambda: self._schedule_batch_apply())

        worker.batch_result.connect(on_batch_result)

        def on_refresh_finished():
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(300)
            except Exception:
                pass
            try:
                thread.deleteLater()
            except Exception:
                pass
            self._refresh_thread = None
            self._refresh_worker = None
            QTimer.singleShot(200, lambda: self._maybe_update_activated_load_path())
            QTimer.singleShot(200, lambda: self._safe_hide_refresh_overlay())
            QTimer.singleShot(250, lambda: self.refresh_completed.emit())

        worker.finished.connect(on_refresh_finished)
        thread.started.connect(worker.run)
        self._refresh_thread = thread
        self._refresh_worker = worker
        thread.start()

    def _safe_hide_refresh_overlay(self):
        if hasattr(self, "_refresh_overlay") and self._refresh_overlay is not None:
            try:
                self._refresh_overlay.hide()
            except Exception:
                pass
            try:
                self._refresh_overlay.deleteLater()
            except Exception:
                pass
            self._refresh_overlay = None

    def _maybe_update_activated_load_path(self):
        if not self._current_activated_load_path:
            return
        info = self._get_activated_info()
        if not info:
            return
        new_load_path = info["load_path"]
        if new_load_path and new_load_path != self._current_activated_load_path:
            old_path = self._current_activated_load_path
            self._current_activated_load_path = new_load_path
            self.deactivated_file_changed.emit(old_path)
            self.activated_file_changed.emit(new_load_path)

    def refresh_and_async_update(self):
        # 先完整重建 outfit_index.json 索引（基于实际文件，处理同名文件）
        if self.exported_root_dir:
            self._reload_outfit_index_from_disk()
        # 重建索引后再刷新文件树
        self.refresh()
        if self.exported_root_dir:
            QTimer.singleShot(50, lambda: self.start_async_refresh_for_target_change())

    def _schedule_batch_apply(self):
        ctx = getattr(self, "_refresh_ctx", None)
        if ctx is None:
            return
        if ctx.get("refresh_id") != getattr(self, "_refresh_id", 0):
            self._refresh_ctx = None
            return
        queue = ctx.get("queue")
        index = ctx.get("index", 0)
        batch_size = ctx.get("batch_size", 50)
        p2i = ctx.get("path_to_item")
        if not queue or not p2i or index >= len(queue):
            self._refresh_ctx = None
            return
        end = min(index + batch_size, len(queue))
        ctx["index"] = end
        self._refresh_ctx = ctx
        for path, is_completed, exported_path in queue[index:end]:
            item = p2i.get(path)
            if not item:
                continue
            try:
                meta = item.data(0, Qt.ItemDataRole.UserRole)
                if not meta or meta.get("type") != "file":
                    continue
                self._apply_completed_style(item, is_completed)
                entry_name = os.path.basename(path)
                has_pf = self._has_pf_config(path)
                label = self._build_file_label(entry_name, is_completed, has_pf)
                meta["has_pf"] = has_pf
                item.setData(0, Qt.ItemDataRole.UserRole, meta)
                item.setText(0, label)
                meta["exported_path"] = exported_path or None
                item.setData(0, Qt.ItemDataRole.UserRole, meta)
            except RuntimeError:
                # QTreeWidgetItem 已被删除（例如用户在此期间触发了 refresh 重建树），跳过
                continue
        QTimer.singleShot(0, lambda: self._schedule_batch_apply())

    @staticmethod
    def _collect_file_paths(item: QTreeWidgetItem, out: List[str]):
        if not item:
            return
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if meta and meta.get("type") == "file":
            out.append(meta["path"])
        for i in range(item.childCount()):
            FileTree._collect_file_paths(item.child(i), out)

    def refresh(self):
        # 取消正在进行的异步刷新，防止旧的回调访问已被删除的 QTreeWidgetItem
        self._cancel_existing_refresh()
        checked_paths = self._collect_checked_paths()
        activated_info = self._get_activated_info()
        self._build_tree()
        self._tree.expandAll()
        QTimer.singleShot(50, self._ensure_column_width)
        path_to_item: dict[str, QTreeWidgetItem] = {}
        for i in range(self._tree.topLevelItemCount()):
            self._index_items(self._tree.topLevelItem(i), path_to_item)
        if checked_paths:
            for i in range(self._tree.topLevelItemCount()):
                self._uncheck_all(self._tree.topLevelItem(i))
            for p in checked_paths:
                item = path_to_item.get(p)
                if item:
                    item.setCheckState(0, Qt.CheckState.Checked)
            self._refresh_file_set()
            self.selected_files_changed.emit(list(self._file_set))
        if activated_info:
            original_path = activated_info["original_path"]
            item_to_select = path_to_item.get(original_path)
            if not item_to_select:
                old_load_path = activated_info["load_path"]
                item_to_select = path_to_item.get(old_load_path)
            if item_to_select:
                meta = item_to_select.data(0, Qt.ItemDataRole.UserRole)
                new_load_path = (meta.get("exported_path") or meta.get("path")) if meta else original_path
                parent = item_to_select.parent()
                while parent:
                    parent.setExpanded(True)
                    parent = parent.parent()
                self._tree.itemSelectionChanged.disconnect(self._on_item_selection_changed)
                self._tree.clearSelection()
                self._tree.setCurrentItem(item_to_select)
                item_to_select.setSelected(True)
                self._tree.itemSelectionChanged.connect(self._on_item_selection_changed)
                self._tree.scrollToItem(item_to_select)
                self._current_activated_load_path = new_load_path
                QTimer.singleShot(30, lambda p=new_load_path: self.activated_file_changed.emit(p))

    # ---- Public API ----

    def get_selected_files(self) -> List[str]:
        return list(self._file_set)

    def get_activated_file_path(self) -> Optional[str]:
        info = self._get_activated_info()
        return info["original_path"] if info else None

    def get_activated_load_path(self) -> Optional[str]:
        info = self._get_activated_info()
        return info["load_path"] if info else None

    def get_all_file_paths(self) -> List[str]:
        all_files: Set[str] = set()
        for i in range(self._tree.topLevelItemCount()):
            self._collect_all(self._tree.topLevelItem(i), all_files)
        return list(all_files)

    def _collect_all(self, item: QTreeWidgetItem, out: Set[str]):
        if not item:
            return
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta:
            return
        if meta["type"] == "file":
            out.add(meta["path"])
        for i in range(item.childCount()):
            self._collect_all(item.child(i), out)

    def set_selected_files(self, paths: List[str]):
        for i in range(self._tree.topLevelItemCount()):
            self._uncheck_all(self._tree.topLevelItem(i))
        path_to_item: dict[str, QTreeWidgetItem] = {}
        for i in range(self._tree.topLevelItemCount()):
            self._index_items(self._tree.topLevelItem(i), path_to_item)
        for p in paths:
            item = path_to_item.get(p)
            if item:
                item.setCheckState(0, Qt.CheckState.Checked)
        self._refresh_file_set()
        self.selected_files_changed.emit(list(self._file_set))

    def activate_file(self, path: str) -> bool:
        if not path:
            return False
        path_to_item: dict[str, QTreeWidgetItem] = {}
        for i in range(self._tree.topLevelItemCount()):
            self._index_items(self._tree.topLevelItem(i), path_to_item)
        item = path_to_item.get(path)
        if not item:
            return False
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta or meta.get("type") != "file":
            return False
        parent = item.parent()
        while parent:
            parent.setExpanded(True)
            parent = parent.parent()
        item.setCheckState(0, Qt.CheckState.Checked)
        self._refresh_file_set()
        self.selected_files_changed.emit(list(self._file_set))
        self._tree.itemSelectionChanged.disconnect(self._on_item_selection_changed)
        try:
            self._tree.clearSelection()
            self._tree.setCurrentItem(item)
            item.setSelected(True)
            self._tree.scrollToItem(item)
        finally:
            self._tree.itemSelectionChanged.connect(self._on_item_selection_changed)
        load_path = meta.get("exported_path") or meta.get("path")
        self._current_activated_load_path = load_path
        QTimer.singleShot(30, lambda p=load_path: self.activated_file_changed.emit(p))
        return True

    # ---- Helper methods ----

    def _uncheck_all(self, item: QTreeWidgetItem):
        if not item:
            return
        item.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Unchecked)
        for i in range(item.childCount()):
            self._uncheck_all(item.child(i))

    def _index_items(self, item: QTreeWidgetItem, mapping: dict[str, QTreeWidgetItem]):
        if not item:
            return
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if meta and meta["type"] == "file":
            mapping[meta["path"]] = item
        for i in range(item.childCount()):
            self._index_items(item.child(i), mapping)

    # ---- Revert ----

    def revert_checked_to_origin(self):
        if not self.exported_root_dir:
            return
        checked_outfit_paths: Set[str] = set()
        for i in range(self._tree.topLevelItemCount()):
            self._collect_checked_original_paths(self._tree.topLevelItem(i), checked_outfit_paths)
        if not checked_outfit_paths:
            msg = self.T["revert_no_selection_msg"] if self.T else "No files selected."
            title = self.T["revert_no_selection_title"] if self.T else "No Selection"
            from .dialogs import DarkMessageBox
            dlg = DarkMessageBox(self, title=title, text=msg, icon=QMessageBox.Icon.Warning)
            dlg.exec()
            return
        targets = self.selected_target_bodies_paths or []
        if not targets:
            target = self.active_target_body_path
            if target:
                targets = [target]
        if not targets:
            return
        self._cancel_existing_refresh()
        revert_text = self.T.get("reverting_queue_text") if self.T else "Reverting files..."
        self._show_tree_loading_overlay(text=revert_text)
        checked_paths_list = list(checked_outfit_paths)
        thread = QThread()
        thread.setObjectName("OutfitRevertThread")
        from core.outfit_revert_worker import OutfitRevertWorker
        worker = OutfitRevertWorker(
            root_dir=self.root_dir,
            exported_root_dir=self.exported_root_dir,
            target_body_root_dir=self.target_body_root_dir,
            checked_outfit_paths=checked_paths_list,
            targets=targets,
            max_workers=self.max_workers,
        )
        worker.moveToThread(thread)

        def on_revert_finished():
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(300)
            except Exception:
                pass
            try:
                thread.deleteLater()
            except Exception:
                pass
            self._refresh_thread = None
            self._refresh_worker = None
            QTimer.singleShot(50, lambda: self.start_async_refresh_for_target_change())

        worker.finished.connect(on_revert_finished)

        def on_revert_error(msg: str):
            if hasattr(self, "_refresh_overlay") and self._refresh_overlay is not None:
                try:
                    self._refresh_overlay.hide()
                except Exception:
                    pass
                try:
                    self._refresh_overlay.deleteLater()
                except Exception:
                    pass
                self._refresh_overlay = None
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(300)
            except Exception:
                pass
            try:
                thread.deleteLater()
            except Exception:
                pass
            self._refresh_thread = None
            self._refresh_worker = None
            from .dialogs import show_error
            show_error(self, msg, T=self.T)

        worker.error.connect(on_revert_error)
        thread.started.connect(worker.run)
        self._refresh_thread = thread
        self._refresh_worker = worker
        thread.start()

    def _collect_checked_original_paths(self, item: QTreeWidgetItem, out: Set[str]):
        if not item:
            return
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta:
            return
        check = item.checkState(0)
        if meta["type"] == "file":
            if check == Qt.CheckState.Checked:
                out.add(meta["path"])
        elif meta["type"] == "dir" and check == Qt.CheckState.Checked:
            for i in range(item.childCount()):
                self._collect_all_original_in_item(item.child(i), out)
        else:
            for i in range(item.childCount()):
                self._collect_checked_original_paths(item.child(i), out)

    def _collect_all_original_in_item(self, item: QTreeWidgetItem, out: Set[str]):
        if not item:
            return
        meta = item.data(0, Qt.ItemDataRole.UserRole)
        if not meta:
            return
        if meta["type"] == "file":
            out.add(meta["path"])
        for i in range(item.childCount()):
            self._collect_all_original_in_item(item.child(i), out)

    # ---- Select / Deselect all ----

    def select_all(self):
        """勾选所有文件（包括目录下的所有文件）。"""
        for i in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(i)
            item.setData(0, Qt.ItemDataRole.CheckStateRole, Qt.CheckState.Checked)
            self._set_children_check_state(item, Qt.CheckState.Checked)
        self._refresh_file_set()
        self.selected_files_changed.emit(list(self._file_set))

    def deselect_all(self):
        """取消勾选所有文件。"""
        for i in range(self._tree.topLevelItemCount()):
            self._uncheck_all(self._tree.topLevelItem(i))
        self._file_set.clear()
        self.selected_files_changed.emit([])

    # ---- Dynamic dir switching (for character switch) ----

    def set_root_dir(self, root_dir: str):
        """动态设置根目录并重建树（用于角色切换）"""
        self.root_dir = os.path.abspath(root_dir)
        os.makedirs(self.root_dir, exist_ok=True)
        self._outfit_index = self._load_outfit_index()
        self._file_set = set()
        self._current_activated_load_path = None
        self._build_tree()
        self._tree.expandAll()
        QTimer.singleShot(200, self._ensure_column_width)

    def set_exported_root_dir(self, exported_root_dir: Optional[str]):
        """动态设置导出根目录并更新 project_root（用于角色切换）"""
        self.exported_root_dir = os.path.abspath(exported_root_dir) if exported_root_dir else None
        # exported_root_dir = {project_root}/exported_outfit/{char_id}/
        # 所以需要向上走两级：先回到 exported_outfit/，再回到 project_root
        self.project_root = os.path.abspath(os.path.join(self.exported_root_dir, "..", "..")) if self.exported_root_dir else None
        self._outfit_index = self._load_outfit_index()

    def set_target_body_root_dir(self, target_body_root_dir: Optional[str]):
        """动态设置目标身体根目录（用于角色切换）"""
        self.target_body_root_dir = os.path.abspath(target_body_root_dir) if target_body_root_dir else None

    # ---- Language update ----

    def update_language(self, T):
        self.T = T
        if not T:
            return
        if self.btn_expand:
            self.btn_expand.setToolTip(T.get("tooltip_expand_all", "Expand all"))
        if self.btn_collapse:
            self.btn_collapse.setToolTip(T.get("tooltip_collapse_all", "Collapse all"))
        if self.btn_refresh:
            self.btn_refresh.setToolTip(T.get("tooltip_refresh", "Refresh"))
        if self.btn_select_all:
            self.btn_select_all.setToolTip(T.get("tooltip_select_all", "Select all"))
        if self.btn_deselect_all:
            self.btn_deselect_all.setToolTip(T.get("tooltip_deselect_all", "Deselect all"))
        if self.btn_revert:
            self.btn_revert.setText(T.get("btn_revert", "Revert to Origin"))
            self.btn_revert.setToolTip(T.get("tooltip_revert", ""))

    # ---- Utility ----

    @staticmethod
    def _remove_empty_parent_dirs(dir_path: str):
        if not dir_path or not os.path.isdir(dir_path):
            return
        try:
            while dir_path:
                if os.path.isdir(dir_path) and not os.listdir(dir_path):
                    os.rmdir(dir_path)
                    dir_path = os.path.dirname(dir_path)
                else:
                    break
        except OSError:
            pass
