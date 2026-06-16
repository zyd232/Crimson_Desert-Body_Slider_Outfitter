"""
Body Slider Outfitter - 对话框模块

职责：
- 统一管理所有弹窗对话框（Dialog）。
- 样式全部从 gui.styles 导入，不内联 QSS。
- 提供便捷的 show_error / show_warning / show_info 等辅助函数。
- 所有弹窗使用 DialogFramelessMixin 获得 Win11 系统级圆角 + 阴影。
"""

import os
from typing import Any, Dict, List, Optional, Set

from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import (
    Qt,
    QTimer,
)

from .dialog_helper import DialogFramelessMixin
from .styles import (
    DARK_MESSAGEBOX_CONTENT_WIDGET_STYLE,
    DARK_MESSAGEBOX_TEXT_LABEL_STYLE,
    DARK_MESSAGEBOX_ICON_LABEL_STYLE,
    DARK_MESSAGEBOX_ICON_LABEL_WARNING_STYLE,
    DARK_MESSAGEBOX_OK_BUTTON_STYLE,
    COLOR_BG_SURFACE,
    COLOR_BG_INPUT,
    COLOR_ACCENT,
    COLOR_TEXT,
    COLOR_TEXT_SEPIA,
    COLOR_BORDER_ACCENT,
    CHAR_PACK_DIALOG_CHECKBOX_STYLE,
    CHAR_PACK_TAG_EXISTS_STYLE,
    CHAR_PACK_TAG_OUTFIT_STYLE,
)


# ==========================================
# 1. DarkMessageBox
# ==========================================

class DarkMessageBox(DialogFramelessMixin, QDialog):
    """
    深色主题消息框，支持自定义图标与文字内容。
    使用 DialogFramelessMixin 获得 Win11 系统级圆角 + 阴影 + 自定义标题栏。
    """

    def __init__(
        self,
        parent=None,
        title: str = "",
        text: str = "",
        icon: QMessageBox.Icon = QMessageBox.Icon.Warning,
        T=None,
    ):
        super().__init__(parent)
        self.T = T

        # 使用 DialogFramelessMixin 初始化（无边框 + 自定义标题栏 + DWM 圆角）
        self._init_dialog_frameless(title)
        self.setModal(True)
        self.setMinimumWidth(360)

        # 获取主布局（标题栏已添加）
        main_layout = self.layout()

        # Content area
        content = QWidget()
        content.setStyleSheet(DARK_MESSAGEBOX_CONTENT_WIDGET_STYLE)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 14, 16, 10)
        content_layout.setSpacing(8)

        # Icon + text widget
        icon_text_widget = QWidget()
        icon_text_layout = QHBoxLayout(icon_text_widget)
        icon_text_layout.setContentsMargins(0, 0, 0, 0)
        icon_text_layout.setSpacing(10)
        icon_text_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        icon_label = QLabel()
        icon_label.setFixedWidth(28)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        icon_map = {
            QMessageBox.Icon.Information: "\u2139",
            QMessageBox.Icon.Warning: "\u26a0",
            QMessageBox.Icon.Critical: "\u2716",
            QMessageBox.Icon.Question: "\u2753",
        }
        symbol = icon_map.get(icon, "\u26a0")
        icon_label.setText(symbol)

        if icon in (QMessageBox.Icon.Warning, QMessageBox.Icon.Critical):
            icon_label.setStyleSheet(DARK_MESSAGEBOX_ICON_LABEL_WARNING_STYLE)
        else:
            icon_label.setStyleSheet(DARK_MESSAGEBOX_ICON_LABEL_STYLE)

        icon_text_layout.addWidget(icon_label)

        text_label = QLabel(text)
        text_label.setWordWrap(True)
        text_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        text_label.setStyleSheet(DARK_MESSAGEBOX_TEXT_LABEL_STYLE)
        icon_text_layout.addWidget(text_label, stretch=1)

        # Scroll area wrapping the content
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        scroll.setWidget(icon_text_widget)

        content_layout.addWidget(scroll)

        # Button row (fixed at bottom, outside scroll)
        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(16, 4, 16, 12)
        btn_layout.addStretch()

        ok_text = T.get("btn_ok", "OK") if T else "OK"
        ok_btn = QPushButton(ok_text)
        ok_btn.setObjectName("btn_dialog_primary")
        ok_btn.setFixedSize(110, 32)
        ok_btn.setStyleSheet(DARK_MESSAGEBOX_OK_BUTTON_STYLE)
        ok_btn.clicked.connect(lambda: self.accept())
        btn_layout.addWidget(ok_btn)

        content_layout.addLayout(btn_layout)
        main_layout.addWidget(content)

        # Enforce max height: not taller than parent window
        parent_win = self.parent()
        if isinstance(parent_win, QWidget) and parent_win.isVisible():
            max_h = int(parent_win.height())
        else:
            max_h = 600
        max_h = max(200, min(max_h, 900))
        self.setMaximumHeight(max_h)

        self.resize(self.minimumSizeHint().width(), min(300, max_h))
        self.adjustSize()


# ==========================================
# 2. 辅助函数: show_error / show_warning / show_info
# ==========================================

def show_error(parent, message: str, T=None, root_dir=None, exc_info=None, prefix="error"):
    """
    Show an error dialog and write a log file to error_report/.
    """
    from core.error_handler import write_error_report, show_error_dialog

    if root_dir and T:
        show_error_dialog(
            parent=parent,
            root_dir=root_dir,
            T=T,
            title_key="error.generic_title",
            message_key="error.generic_message",
            exc_info=exc_info,
            error_message=message,
            prefix=prefix,
        )
        return

    # Fallback: simple dialog
    title = T.get("msg_error", "Error") if T else "Error"
    short = message
    if len(short) > 300:
        short = short[:297] + "..."
    dlg = DarkMessageBox(parent, title=title, text=short, icon=QMessageBox.Icon.Critical, T=T)
    dlg.exec()


def show_warning(parent, message: str, title: str = "", T=None):
    if not title:
        title = T.get("msg_warning", "Warning") if T else "Warning"
    dlg = DarkMessageBox(parent, title=title, text=message, icon=QMessageBox.Icon.Warning, T=T)
    dlg.exec()


def show_info(parent, message: str, title: str = "", T=None):
    if not title:
        title = T.get("msg_information", "Information") if T else "Information"
    dlg = DarkMessageBox(parent, title=title, text=message, icon=QMessageBox.Icon.Information, T=T)
    dlg.exec()


# ==========================================
# 3. _ExportCompleteDialog / show_export_complete
# ==========================================

class _ExportCompleteDialog(DialogFramelessMixin, QDialog):
    """
    导出完成对话框，包含"打开文件夹"按钮。
    使用 DialogFramelessMixin 获得 Win11 系统级圆角 + 阴影 + 自定义标题栏。
    """

    def __init__(self, parent, message: str, title: str, folder_path: str, T=None):
        super().__init__(parent)
        self.folder_path = os.path.dirname(os.path.abspath(folder_path))
        self.T = T

        # 使用 DialogFramelessMixin 初始化
        self._init_dialog_frameless(title)
        self.setModal(True)
        self.setMinimumWidth(420)

        main_layout = self.layout()

        # Content
        content = QWidget()
        content.setStyleSheet(DARK_MESSAGEBOX_CONTENT_WIDGET_STYLE)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 14, 16, 12)
        content_layout.setSpacing(8)

        icon_content = QHBoxLayout()
        icon_content.setSpacing(10)
        icon_content.setAlignment(Qt.AlignmentFlag.AlignTop)

        icon_label = QLabel("\u2139")
        icon_label.setFixedWidth(28)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        icon_label.setStyleSheet(DARK_MESSAGEBOX_ICON_LABEL_STYLE)
        icon_content.addWidget(icon_label)

        text_label = QLabel(message)
        text_label.setWordWrap(True)
        text_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        text_label.setStyleSheet(DARK_MESSAGEBOX_TEXT_LABEL_STYLE)
        icon_content.addWidget(text_label, stretch=1)

        content_layout.addLayout(icon_content)

        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(16, 4, 16, 12)
        btn_layout.setSpacing(8)
        btn_layout.addStretch()

        ok_text = self.T.get("btn_ok", "OK") if self.T else "OK"
        open_btn_text = (self.T.get("btn_open_folder", "Open Folder")
                         if self.T else "Open Folder")

        ok_btn = QPushButton(ok_text)
        ok_btn.setObjectName("btn_dialog_primary")
        ok_btn.setFixedSize(110, 32)
        ok_btn.setStyleSheet(DARK_MESSAGEBOX_OK_BUTTON_STYLE)
        ok_btn.clicked.connect(self.accept)

        open_btn = QPushButton(open_btn_text)
        open_btn.setObjectName("btn_dialog_primary")
        open_btn.setFixedSize(110, 32)
        open_btn.setStyleSheet(DARK_MESSAGEBOX_OK_BUTTON_STYLE)
        open_btn.clicked.connect(self._open_folder)

        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(open_btn)

        content_layout.addLayout(btn_layout)
        main_layout.addWidget(content)

    def _open_folder(self):
        try:
            if os.name == "nt":
                os.startfile(self.folder_path)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", self.folder_path], detach=True)
        except Exception:
            pass


def show_export_complete(parent, message: str, title: str, folder_path: str, T=None):
    dlg = _ExportCompleteDialog(parent, message, title, folder_path, T=T)
    dlg.exec()


# ==========================================
# 4. CharacterPackLoadDialog
# ==========================================

class CharacterPackLoadDialog(DialogFramelessMixin, QDialog):
    """
    角色包加载对话框：从包中选择要导入的单个角色。
    使用 DialogFramelessMixin 获得 Win11 系统级圆角 + 阴影 + 自定义标题栏。

    严格参考 Body Slider Pro 的 CharacterPackLoadDialog 样式：
    - 标题栏：橙色背景 #PackDialogTitleBar
    - 滚动区域：#PackDialogScrollArea 带边框 + 圆角
    - 每个角色行：QCheckBox + 独立标签（QLabel 带 tag 样式）
      - "already exists" 标签 (CHAR_PACK_TAG_EXISTS_STYLE - 红色调)
      - "\U0001f455 Outfit" 标签 (CHAR_PACK_TAG_OUTFIT_STYLE - 强调色)
    - 按钮：#PackDialogExportButton (OK) + #PackDialogCancelButton (Cancel)
    """

    def __init__(
        self,
        character_ids: List[str],
        T: Any,
        parent: Optional[QWidget] = None,
        existing_ids: Optional[Set[str]] = None,
        pack_has_outfit_ids: Optional[Set[str]] = None,
    ):
        super().__init__(parent)
        self.T = T
        self.character_ids = character_ids or []
        self.existing_ids = existing_ids or set()
        self.pack_has_outfit_ids = pack_has_outfit_ids or set()
        self._checkboxes: Dict[str, QCheckBox] = {}
        self._selected_id: Optional[str] = None
        self._btn_ok: Optional[QPushButton] = None

        # 使用 DialogFramelessMixin 初始化
        title_text = self.T.get("char_pack_select_character_title", "Select Character")
        self._init_dialog_frameless(title_text)
        self.setModal(True)
        self.setMinimumWidth(380)

        main_layout = self.layout()

        # Content
        content = QWidget()
        content.setStyleSheet(DARK_MESSAGEBOX_CONTENT_WIDGET_STYLE)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 12, 16, 12)
        content_layout.setSpacing(10)

        info_label = QLabel(
            self.T.get(
                "char_pack_select_character_prompt",
                "Select one character from the pack to import."
            )
        )
        info_label.setObjectName("PackDialogInfoLabel")
        info_label.setWordWrap(True)
        info_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        content_layout.addWidget(info_label)

        # Character list container
        char_list_widget = QWidget()
        char_list_layout = QVBoxLayout(char_list_widget)
        char_list_layout.setContentsMargins(8, 8, 8, 8)
        char_list_layout.setSpacing(6)

        for cid in self.character_ids:
            is_existing = cid in self.existing_ids
            has_outfit = cid in self.pack_has_outfit_ids

            # 每一行：checkbox + 标签区域 (hlayout)
            row_layout = QHBoxLayout()
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(8)

            cb = QCheckBox(cid)
            cb.setStyleSheet(CHAR_PACK_DIALOG_CHECKBOX_STYLE)
            cb.toggled.connect(lambda _, c=cid: self._on_checkbox_toggled(c))
            self._checkboxes[cid] = cb
            row_layout.addWidget(cb, 0)

            # 标签区域
            tag_layout = QHBoxLayout()
            tag_layout.setContentsMargins(0, 0, 0, 0)
            tag_layout.setSpacing(4)

            if is_existing:
                tag_exists = QLabel(
                    self.T.get("char_pack_tag_exists", "already exists")
                )
                tag_exists.setStyleSheet(CHAR_PACK_TAG_EXISTS_STYLE)
                tag_layout.addWidget(tag_exists)

            if has_outfit:
                tag_outfit = QLabel("\U0001f455 Outfit")
                tag_outfit.setStyleSheet(CHAR_PACK_TAG_OUTFIT_STYLE)
                tag_layout.addWidget(tag_outfit)

            row_layout.addLayout(tag_layout)
            char_list_layout.addLayout(row_layout)

        # Wrap in scroll area (always use scroll area for consistency)
        # setWidgetResizable(False) keeps character items at their natural height
        scroll = QScrollArea()
        scroll.setObjectName("PackDialogScrollArea")
        scroll.setWidgetResizable(False)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setWidget(char_list_widget)
        scroll.setMinimumHeight(80)
        scroll.setMaximumHeight(320)
        content_layout.addWidget(scroll)

        # Button row
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.setSpacing(8)
        btn_row.addStretch()

        btn_ok = QPushButton(self.T.get("char_pack_select_ok", "OK"))
        btn_ok.setObjectName("btn_dialog_primary")
        btn_ok.setFixedSize(110, 32)
        btn_ok.setStyleSheet(DARK_MESSAGEBOX_OK_BUTTON_STYLE)
        btn_ok.clicked.connect(self._on_ok)
        btn_ok.setEnabled(False)
        self._btn_ok = btn_ok

        btn_cancel = QPushButton(self.T.get("char_pack_select_cancel", "Cancel"))
        btn_cancel.setObjectName("btn_dialog_primary")
        btn_cancel.setFixedSize(110, 32)
        btn_cancel.setStyleSheet(DARK_MESSAGEBOX_OK_BUTTON_STYLE)
        btn_cancel.clicked.connect(self.reject)

        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        content_layout.addLayout(btn_row)

        main_layout.addWidget(content)

        if len(self.character_ids) == 1:
            cid = self.character_ids[0]
            self._checkboxes[cid].setChecked(True)
            self._selected_id = cid
            self._btn_ok.setEnabled(True)

    def _on_checkbox_toggled(self, cid: str):
        cb = self._checkboxes[cid]
        if cb.isChecked():
            for c, box in self._checkboxes.items():
                if c != cid and box.isChecked():
                    box.setChecked(False)
            self._selected_id = cid
        else:
            self._selected_id = None

        if self._btn_ok:
            self._btn_ok.setEnabled(self._selected_id is not None)

    def _on_ok(self):
        if self._selected_id:
            self.accept()

    def get_selected_id(self) -> Optional[str]:
        return self._selected_id
