"""
角色排序对话框

支持拖拽排序的角色列表弹窗，参照 Body Slider 的 CharacterSortDialog 交互逻辑实现。

关键交互：
- 使用 DialogFramelessMixin 获得 Win11 系统级圆角 + 阴影 + 自定义标题栏
- 列表行支持鼠标拖拽重排序（通过 scroll_widget 安装事件过滤器）
- 长文本自动滚动显示
"""

from typing import Any, Dict, List, Optional

from PyQt6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import (
    QEvent,
    QPoint,
    QRectF,
    QTimer,
    Qt,
)
from PyQt6.QtGui import (
    QFontMetrics,
    QTextOption,
)

from .dialog_helper import DialogFramelessMixin
from gui.styles import (
    COLOR_BG_PANEL,
    COLOR_BORDER,
    SORT_DIALOG_CONTENT_WIDGET_STYLE,
    SORT_DIALOG_HINT_LABEL_STYLE,
    SORT_DIALOG_SCROLL_STYLE,
    SORT_DIALOG_ROW_STYLE,
    SORT_DIALOG_NAME_LABEL_STYLE,
    SORT_DIALOG_ID_LABEL_STYLE,
    SORT_DIALOG_BUTTON_STYLE,
)


# ==========================================
# CharacterSortRow - 排序行
# ==========================================

class CharacterSortRow(QWidget):
    """排序对话框中的单行，支持长文本自动滚动。"""

    def __init__(self, T: Any, name: str, char_id: str, parent=None):
        super().__init__(parent)
        self.T = T
        self.char_id = char_id
        self.setMinimumHeight(32)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(8)

        self.lbl_name = QLabel(name)
        self.lbl_name.setStyleSheet(SORT_DIALOG_NAME_LABEL_STYLE)
        self.setStyleSheet(SORT_DIALOG_ROW_STYLE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lbl_name.setToolTip(name)

        self.lbl_id = QLabel(char_id)
        self.lbl_id.setStyleSheet(SORT_DIALOG_ID_LABEL_STYLE)
        self.lbl_id.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
        self.lbl_id.setToolTip(char_id)

        layout.addWidget(self.lbl_name, stretch=1)
        layout.addWidget(self.lbl_id, stretch=0)

        # 长文本滚动
        self._scroll_timer: Optional[QTimer] = None
        self._scroll_pos = 0
        self._scroll_dir = 1
        self.installEventFilter(self)

    def eventFilter(self, obj, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Enter:
            self._start_scroll_if_needed()
        elif event.type() == QEvent.Type.Leave:
            self._stop_scroll()
        return super().eventFilter(obj, event)

    def _start_scroll_if_needed(self):
        self._stop_scroll()
        if not self.lbl_name:
            return
        fm = QFontMetrics(self.lbl_name.font())
        text = self.lbl_name.text() or ""
        if fm.horizontalAdvance(text) <= self.lbl_name.width():
            return
        self._scroll_timer = QTimer(self)
        self._scroll_timer.timeout.connect(self._on_scroll_tick)
        self._scroll_timer.start(30)

    def _on_scroll_tick(self):
        if not self.lbl_name:
            self._stop_scroll()
            return
        text = (self.lbl_name.property("_fullText") or self.lbl_name.text() or "")
        if not text:
            self._stop_scroll()
            return
        if not self.lbl_name.property("_fullText"):
            self.lbl_name.setProperty("_fullText", text)
        fm = QFontMetrics(self.lbl_name.font())
        w = self.lbl_name.width()
        start = self._scroll_pos
        end = start + w
        total = fm.horizontalAdvance(text)
        if end >= total:
            self._scroll_dir = -1
        if start <= 0:
            self._scroll_dir = 1
        self._scroll_pos += self._scroll_dir * 2
        self._scroll_pos = max(0, min(self._scroll_pos, max(0, total - 4)))
        offset_chars = int(self._scroll_pos * len(text) / max(1, total))
        offset_chars = offset_chars % max(1, len(text))
        rotated = text[offset_chars:] + "..." + text[:offset_chars]
        self.lbl_name.setText(fm.elidedText(rotated, QTextOption.ElideRight, w))
        self.lbl_name.setToolTip(text)

    def _stop_scroll(self):
        if self._scroll_timer:
            self._scroll_timer.stop()
            self._scroll_timer = None
        full = self.lbl_name.property("_fullText")
        if full:
            fm = QFontMetrics(self.lbl_name.font())
            self.lbl_name.setText(fm.elidedText(full, QTextOption.ElideMiddle, self.lbl_name.width()))


# ==========================================
# CharacterSortDialog - 角色排序对话框
# ==========================================

class CharacterSortDialog(DialogFramelessMixin, QDialog):
    """
    角色排序对话框：显示角色列表，用户可以通过拖拽调整顺序。

    使用 DialogFramelessMixin 获得：
    - Win11 系统级圆角 + 阴影
    - 自定义标题栏（可拖拽）

    关键交互（参照 Body Slider）：
    - 通过 eventFilter 安装到 scroll_widget 上捕获鼠标事件
    - 鼠标按下/移动/释放均在 scroll_widget 坐标系中处理行拖拽
    - 自动滚动支持拖拽到边界时自动滚动
    """

    def __init__(
        self,
        T: Any,
        characters: dict,
        parent=None,
    ):
        """
        :param T: 翻译代理
        :param characters: {char_id: {"display_name": str, ...}, ...} 有序字典
        :param parent: 父窗口
        """
        super().__init__(parent)
        self.T = T
        self.characters = characters

        # 使用 DialogFramelessMixin 初始化（无边框 + 自定义标题栏 + DWM 圆角）
        title_text = self.T.get("tab_sort_chars", "Sort Characters")
        self._init_dialog_frameless(title_text)
        self.setModal(True)

        self.setMinimumSize(360, 260)
        self.resize(420, 380)

        # 行列表
        self.rows: List[CharacterSortRow] = []
        self.char_items: List[Dict[str, str]] = []
        for char_id, info in self.characters.items():
            display_name = info.get("display_name", char_id)
            self.char_items.append({"name": display_name, "id": char_id})

        self._result: Optional[List[str]] = None

        self._build_ui()

        # 拖拽状态
        self._drag_start_pos: Optional[QPoint] = None
        self._drag_row: Optional[CharacterSortRow] = None
        self._drag_index: int = -1
        self._dragging = False
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(20)
        self._scroll_timer.timeout.connect(self._auto_scroll_while_drag)

    def _build_ui(self):
        """构建排序对话框 UI。"""
        # 获取主布局（标题栏已由 _init_dialog_frameless 添加）
        main_layout = self.layout()

        # Content
        content = QWidget()
        content.setStyleSheet(SORT_DIALOG_CONTENT_WIDGET_STYLE)
        lay = QVBoxLayout(content)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(6)

        # Hint label
        hint = QLabel(self.T.get("sort_drag_hint", "Drag rows to reorder characters."))
        hint.setStyleSheet(SORT_DIALOG_HINT_LABEL_STYLE)
        lay.addWidget(hint)

        # Scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet(SORT_DIALOG_SCROLL_STYLE)

        scroll_widget = QWidget()
        scroll_widget.setStyleSheet("QWidget { background: transparent; }")
        self.rows_layout = QVBoxLayout(scroll_widget)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        scroll.setWidget(scroll_widget)
        lay.addWidget(scroll, stretch=1)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        btn_ok = QPushButton(self.T.get("btn_ok", "OK"))
        btn_ok.setObjectName("btn_base_secondary")
        btn_ok.setFixedSize(90, 28)
        btn_ok.setStyleSheet(SORT_DIALOG_BUTTON_STYLE)
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.clicked.connect(self._on_accept)

        btn_cancel = QPushButton(self.T.get("btn_cancel", "Cancel"))
        btn_cancel.setObjectName("btn_base_secondary")
        btn_cancel.setFixedSize(90, 28)
        btn_cancel.setStyleSheet(SORT_DIALOG_BUTTON_STYLE)
        btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cancel.clicked.connect(lambda: self.done(QDialog.DialogCode.Rejected))

        btn_row.addWidget(btn_ok)
        btn_row.addWidget(btn_cancel)
        lay.addLayout(btn_row)

        main_layout.addWidget(content)

        # 添加行和分割线
        self._separator_frames: List[QFrame] = []
        for i, item in enumerate(self.char_items):
            row = CharacterSortRow(self.T, item["name"], item["id"])
            self.rows_layout.addWidget(row)
            self.rows.append(row)
            # 在行之间添加分割线（最后一行之后不添加）
            if i < len(self.char_items) - 1:
                sep = QFrame()
                sep.setFixedHeight(1)
                sep.setStyleSheet(f"QFrame {{ background-color: {COLOR_BORDER}; border: none; }}")
                self.rows_layout.addWidget(sep)
                self._separator_frames.append(sep)

        # 安装事件过滤器到 scroll_widget（用于捕获行拖拽事件）
        scroll_widget.installEventFilter(self)

    def eventFilter(self, obj, event: QEvent) -> bool:
        # 行拖拽事件处理 - 仅在 scroll_widget 上捕获
        if hasattr(self, "rows_layout") and self.rows_layout is not None:
            scroll_widget = self.rows_layout.parentWidget()
            if obj is scroll_widget and event.type() in (
                QEvent.Type.MouseMove,
                QEvent.Type.MouseButtonPress,
                QEvent.Type.MouseButtonRelease,
            ):
                if self._handle_mouse_event(obj, event):
                    return True
        return super().eventFilter(obj, event)

    def _handle_mouse_event(self, obj, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() != Qt.MouseButton.LeftButton:
                return False
            pos = event.pos()
            idx = self._index_at(pos)
            if idx is not None and idx >= 0:
                self._drag_start_pos = pos
                self._drag_index = idx
                self._drag_row = self.rows[idx]
                self._dragging = False
            return True

        if event.type() == QEvent.Type.MouseMove:
            if self._drag_start_pos is None:
                return False
            pos = event.pos()
            if not self._dragging:
                dx = pos.x() - self._drag_start_pos.x()
                dy = pos.y() - self._drag_start_pos.y()
                if (dx * dx + dy * dy) > 9:
                    self._dragging = True
                    self._drag_start_pos = pos
                    self._scroll_timer.start()
            if self._dragging and self._drag_row is not None:
                target_idx = self._index_at(pos)
                if target_idx is not None and target_idx >= 0 and target_idx != self._drag_index:
                    self.move_row(self._drag_index, target_idx)
            return True

        if event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self._scroll_timer.stop()
                self._dragging = False
                self._drag_row = None
                self._drag_index = -1
                self._drag_start_pos = None
            return True

        return False

    def _auto_scroll_while_drag(self):
        if not self._dragging or self._drag_start_pos is None:
            return
        scroll_area = self.findChild(QScrollArea)
        if not scroll_area:
            return
        viewport = scroll_area.viewport()
        global_pos = self.mapToGlobal(self._drag_start_pos)
        vp_pos = viewport.mapFromGlobal(global_pos)
        h = viewport.height()
        bar = scroll_area.verticalScrollBar()
        val = bar.value()
        margin = 20
        step = 8
        if vp_pos.y() <= margin:
            bar.setValue(val - step)
        elif vp_pos.y() >= h - margin:
            bar.setValue(val + step)

    def _index_at(self, pos: QPoint) -> int:
        for i, row in enumerate(self.rows):
            rect = row.geometry()
            if rect.contains(pos):
                return i
        return -1

    def _rebuild_layout(self):
        """重新构建布局：行和分割线交替排列。
        
        只删除分割线，保留行 widget 不被删除，避免拖拽时内容消失和对象被删除的错误。
        """
        # 只删除布局中的分割线（QFrame），保留行 widget
        while self.rows_layout.count():
            child = self.rows_layout.takeAt(0)
            widget = child.widget()
            if widget and isinstance(widget, QFrame):
                # 这是分割线，删除
                widget.deleteLater()
            elif widget:
                # 这是行 widget，暂时保存
                if not hasattr(self, '_temp_rows'):
                    self._temp_rows = []
                self._temp_rows.append(widget)
        
        # 清空分割线列表
        self._separator_frames.clear()
        
        # 按照 self.rows 的顺序重新添加行和分割线
        for i, row in enumerate(self.rows):
            self.rows_layout.addWidget(row)
            if i < len(self.rows) - 1:
                sep = QFrame()
                sep.setFixedHeight(1)
                sep.setStyleSheet(f"QFrame {{ background-color: {COLOR_BORDER}; border: none; }}")
                self.rows_layout.addWidget(sep)
                self._separator_frames.append(sep)
        
        # 清理临时列表
        if hasattr(self, '_temp_rows'):
            delattr(self, '_temp_rows')

    def move_row(self, from_idx: int, to_idx: int):
        if from_idx < 0 or to_idx < 0 or from_idx == to_idx:
            return
        if to_idx >= len(self.rows):
            to_idx = len(self.rows) - 1
        row = self.rows.pop(from_idx)
        item = self.char_items.pop(from_idx)
        self.rows.insert(to_idx, row)
        self.char_items.insert(to_idx, item)
        self._rebuild_layout()
        self._drag_index = to_idx

    def _on_accept(self):
        self._result = [item["id"] for item in self.char_items]
        self.done(QDialog.DialogCode.Accepted)

    def get_result(self) -> Optional[List[str]]:
        return self._result

    def get_order(self) -> Optional[List[str]]:
        return self._result

    def get_new_order(self) -> Optional[List[str]]:
        """别名，供 main_window.py 调用。"""
        return self._result