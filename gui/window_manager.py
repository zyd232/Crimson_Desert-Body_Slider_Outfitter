"""
Body Slider Outfitter - 无边框窗口管理 Mixin

职责：
- 仅负责窗口行为（无边框、拖动、边缘缩放、标题栏结构）。
- 所有视觉样式从 gui.styles 统一引用。
"""

from typing import Any, Callable, Dict, Optional
import sys
import os

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .components import NoWheelComboBox
from PyQt6.QtCore import (
    Qt,
    QTimer,
    QPoint,
    QRect,
    QEvent,
)
from PyQt6.QtGui import (
    QMouseEvent,
    QCursor,
    QPixmap,
)

from .styles import (
    TITLE_BAR_WIDGET_STYLE,
    TITLE_LABEL_STYLE,
    TITLE_SEP_STYLE,
    TITLE_SUB_STYLE,
    LANG_LABEL_STYLE,
    LANG_COMBO_STYLE,
    WINDOW_CONTROL_STYLE,
    WINDOW_CONTROL_SMALL_STYLE,
    WINDOW_CLOSE_STYLE,
)


class FramelessWindowMixin:
    """
    用于 QMainWindow 的无边框窗口 Mixin：
    - 自定义标题栏
    - 拖动
    - 边缘缩放
    """

    def _init_frameless_window(
        self,
        title: str,
        version: Optional[str] = None,
        resize_margin: int = 8,
        on_lang_changed: Optional[Callable[[str], None]] = None,
        languages: Optional[Dict[str, Dict[str, Any]]] = None,
        current_lang: Optional[str] = None,
    ) -> None:
        """
        在子类 __init__ 中调用，完成无边框窗口初始化。
        """
        self._resize_margin = resize_margin

        # 窗口交互状态
        self._drag_pos: Optional[QPoint] = None
        self._resizing = False
        self._resize_edge: Optional[str] = None
        self._resize_start_global: QPoint = QPoint()
        self._resize_start_geom: QRect = QRect()

        # 无边框窗口标志已在 OutfitterMainWindow.__init__ 中设置
        # 这里不再重复 setWindowFlags，以保持与 Body Slider Pro 一致的调用顺序
        self.setMouseTracking(True)

        # 中央容器
        central = self.centralWidget() or QWidget(self)
        if not self.centralWidget():
            self.setCentralWidget(central)

        root_layout = central.layout()
        if root_layout is None:
            root_layout = QVBoxLayout(central)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(0)

        # 创建自定义标题栏（可选传入多语言参数）
        self._title_bar = self._create_title_bar(
            title,
            version,
            on_lang_changed=on_lang_changed,
            languages=languages,
            current_lang=current_lang,
        )
        root_layout.insertWidget(0, self._title_bar)

        # 保留标题引用，供外部动态修改
        self._title_label = self._title_bar.title_label

        # 边缘光标定时器
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(30)
        self._cursor_timer.timeout.connect(self._update_edge_cursor)
        self._cursor_timer.start()

    # ---------- 标题栏 ----------

    def _create_title_bar(
        self,
        title: str,
        version: Optional[str],
        on_lang_changed: Optional[Callable[[str], None]] = None,
        languages: Optional[Dict[str, Dict[str, Any]]] = None,
        current_lang: Optional[str] = None,
    ) -> QWidget:
        title_bar = QWidget()
        title_bar.setObjectName("TitleBarWidget")
        title_bar.setFixedHeight(36)
        title_bar.setStyleSheet(TITLE_BAR_WIDGET_STYLE)

        layout = QHBoxLayout(title_bar)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft)

        # 图标（与 Body Slider Pro 一致：24x24 容器，20x20 图标）
        icon_label = QLabel()
        icon_label.setFixedWidth(24)
        icon_label.setFixedHeight(24)

        icon_root = getattr(sys, "_MEIPASS", "") or getattr(self, "resource_dir", "")
        if not icon_root:
            icon_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        if icon_root:
            icon_path = os.path.join(icon_root, "core", "assets", "icon.ico")
            if not os.path.exists(icon_path):
                icon_path = os.path.join(icon_root, "icon.ico")
            if os.path.exists(icon_path):
                pixmap = QPixmap(icon_path).scaled(
                    20, 20,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                icon_label.setPixmap(pixmap)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_label)

        # 标题（与 Body Slider Pro 一致：主标题 + " - " + "v{version} - by zyd232"）
        title_label = QLabel(title)
        title_label.setStyleSheet(TITLE_LABEL_STYLE)
        layout.addWidget(title_label)
        title_bar.title_label = title_label

        if version:
            sep_label = QLabel(" - ")
            sep_label.setStyleSheet(TITLE_SEP_STYLE)
            layout.addWidget(sep_label)

            subtitle_label = QLabel(f"v{version} - by zyd232")
            subtitle_label.setStyleSheet(TITLE_SUB_STYLE)
            layout.addWidget(subtitle_label)

        layout.addStretch(1)

        # 语言选择器（如果提供了 languages）
        # 风格对齐 Body Slider Pro 的 ui_window_manager.py
        lang_combo = None
        if languages and on_lang_changed:
            # Use i18n key for "Language:" label
            lang_text = (
                self.T.get("label_language", "Language:")
                if hasattr(self, "T") and self.T
                else "Language:"
            )
            lang_label = QLabel(lang_text)
            lang_label.setStyleSheet(LANG_LABEL_STYLE)
            layout.addWidget(lang_label)

            lang_combo = NoWheelComboBox()
            for code, content in languages.items():
                lang_name = content.get("lang_name", code)
                lang_combo.addItem(lang_name, code)

            idx = lang_combo.findData(current_lang)
            if idx >= 0:
                lang_combo.setCurrentIndex(idx)

            # 使用统一样式
            lang_combo.setStyleSheet(LANG_COMBO_STYLE)

            # 设置尺寸：按最长语言名动态计算 combo 与下拉菜单的宽度
            # 确保 combo 本体和下拉选单都能完整显示文字
            fm = lang_combo.fontMetrics()
            max_text_width = 0
            for i in range(lang_combo.count()):
                text = lang_combo.itemText(i)
                w = fm.horizontalAdvance(text)
                if w > max_text_width:
                    max_text_width = w

            # combo 宽度 = 最长文字 + 左右 padding(4+4) + 边框(1+1) + 下拉箭头区域(16) + 额外缓冲(4)
            combo_width = max_text_width + 4 + 4 + 1 + 1 + 16 + 4

            lang_combo.setMinimumWidth(combo_width)
            lang_combo.setMaximumWidth(combo_width)

            # 关键：设置下拉视图的宽度，使其至少与最长选项文字匹配
            # 下拉项样式中有 padding: 4px 6px 和 border-left: 2px + padding-left: 4px
            # 所以 dropdown 宽度 = 最长文字 + 左 padding(6+4) + 右 padding(6) + 边框(1+1) + border-left(2) + 缓冲(2)
            dropdown_width = max_text_width + 6 + 4 + 6 + 1 + 1 + 2 + 2

            # 使用 setView 后设置最小宽度，确保下拉菜单宽度跟随内容
            lang_combo.view().setMinimumWidth(dropdown_width)

            # 绑定变更回调
            lang_combo.currentIndexChanged.connect(
                lambda idx, combo=lang_combo: on_lang_changed(combo.itemData(idx))
            )

            # 设置文本高亮颜色（对齐参考项目）
            from PyQt6.QtGui import QPalette, QColor
            pal = lang_combo.palette()
            pal.setColor(QPalette.ColorRole.Light, QColor("#f4ddc4"))
            pal.setColor(QPalette.ColorRole.Mid, QColor("#f4ddc4"))
            pal.setColor(QPalette.ColorRole.BrightText, QColor("#f4ddc4"))
            lang_combo.setPalette(pal)

            layout.addWidget(lang_combo)

        # 最小化
        btn_min = QPushButton("—")
        btn_min.setFixedSize(36, 26)
        btn_min.setStyleSheet(WINDOW_CONTROL_STYLE)
        btn_min.clicked.connect(self.showMinimized)
        layout.addWidget(btn_min)

        # 最大化
        self.btn_max = QPushButton("□")
        self.btn_max.setFixedSize(36, 26)
        self.btn_max.setStyleSheet(WINDOW_CONTROL_SMALL_STYLE)
        self.btn_max.clicked.connect(self._toggle_maximize)
        layout.addWidget(self.btn_max)

        # 关闭
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(36, 26)
        btn_close.setStyleSheet(WINDOW_CLOSE_STYLE)
        btn_close.clicked.connect(self.close)
        layout.addWidget(btn_close)

        return title_bar

    # ---------- 标题文本 ----------

    def _set_title_text(self, text: str) -> None:
        if hasattr(self, "_title_label") and self._title_label:
            self._title_label.setText(text)

    # ---------- 最大化切换 ----------

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
            if hasattr(self, "btn_max"):
                self.btn_max.setText("□")
        else:
            self.showMaximized()
            if hasattr(self, "btn_max"):
                self.btn_max.setText("❐")

    # ---------- 鼠标事件 ----------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            edge = self._edge_at(pos)

            if edge:
                self._resizing = True
                self._resize_edge = edge
                self._resize_start_global = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
            else:
                self._drag_pos = (
                    event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                )
                self._resizing = False
                self._resize_edge = None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            not self._resizing
            and self._drag_pos is not None
            and event.buttons() == Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = None
            if self._resizing:
                self._resizing = False
                self._resize_edge = None
                self.setCursor(Qt.CursorShape.ArrowCursor)

    # ---------- 边缘检测 ----------

    def _edge_at(self, pos: QPoint) -> Optional[str]:
        margin = self._resize_margin
        rect = self.rect()
        x, y = pos.x(), pos.y()
        w, h = rect.width(), rect.height()

        on_left = x <= margin
        on_right = x >= w - margin
        on_top = y <= margin
        on_bottom = y >= h - margin

        if on_top and on_left:
            return "top_left"
        if on_top and on_right:
            return "top_right"
        if on_bottom and on_left:
            return "bottom_left"
        if on_bottom and on_right:
            return "bottom_right"
        if on_left:
            return "left"
        if on_right:
            return "right"
        if on_top:
            return "top"
        if on_bottom:
            return "bottom"
        return None

    @staticmethod
    def _cursor_for_edge(edge: str) -> "Qt.CursorShape":
        if edge in ("top_left", "bottom_right"):
            return Qt.CursorShape.SizeFDiagCursor
        if edge in ("top_right", "bottom_left"):
            return Qt.CursorShape.SizeBDiagCursor
        if edge in ("left", "right"):
            return Qt.CursorShape.SizeHorCursor
        if edge in ("top", "bottom"):
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    # ---------- 边缘光标 + 缩放 ----------

    def _update_edge_cursor(self) -> None:
        if self._resizing and self._resize_edge:
            global_pos = QCursor.pos()
            delta = global_pos - self._resize_start_global
            geom = self._resize_start_geom
            x, y, w, h = geom.x(), geom.y(), geom.width(), geom.height()

            min_w = self.minimumWidth()
            min_h = self.minimumHeight()
            edge = self._resize_edge

            if "right" in edge:
                w = max(min_w, w + delta.x())
            if "left" in edge:
                new_w = max(min_w, w - delta.x())
                if new_w > min_w:
                    x += delta.x()
                    w = new_w
            if "bottom" in edge:
                h = max(min_h, h + delta.y())
            if "top" in edge:
                new_h = max(min_h, h - delta.y())
                if new_h > min_h:
                    y += delta.y()
                    h = new_h

            self.setGeometry(x, y, w, h)
            return

        global_pos = QCursor.pos()
        local_pos = self.mapFromGlobal(global_pos)
        if not self.rect().contains(local_pos):
            if not self._resizing:
                self.setCursor(Qt.CursorShape.ArrowCursor)
            return

        edge = self._edge_at(local_pos)
        if edge:
            self.setCursor(self._cursor_for_edge(edge))
        else:
            if self.cursor().shape() != Qt.CursorShape.ArrowCursor:
                self.setCursor(Qt.CursorShape.ArrowCursor)

    # ---------- ResizeEvent ----------

    def resizeEvent(self, event) -> None:
        if hasattr(self, "btn_max"):
            if self.isMaximized():
                self.btn_max.setText("❐")
            else:
                self.btn_max.setText("□")
