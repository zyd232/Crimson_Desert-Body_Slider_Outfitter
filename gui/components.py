"""
Body Slider Outfitter - UI 组件模块

职责：
- 封装可复用的自定义控件。
- 样式全部从 gui.styles 导入，不内联 QSS。
- 结构对齐 Body Slider Pro 的 ui_components.py。

注意：所有 Dialog 相关类已抽离到 gui.dialogs 模块。
FileTree 相关类已抽离到 gui.file_tree 模块。
此处保留重定向导入以向后兼容。
"""

from typing import Any, Callable, List, Optional

from PyQt6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QGraphicsOpacityEffect,
    QScrollArea,
    QComboBox,
    QFrame,
    QListView,
)
from PyQt6.QtCore import (
    Qt,
    QEvent,
    QObject,
    QTimer,
    QElapsedTimer,
    QPropertyAnimation,
    QEasingCurve,
    QRectF,
    pyqtSignal,
    QPointF,
    QSize,
)
from PyQt6.QtGui import (
    QMouseEvent,
    QPainter,
    QColor,
    QPainterPath,
    QPen,
    QFont,
)

from .styles import (
    SPINBOX_STYLE,
    LOADING_OVERLAY_ROOT_STYLE,
    LOADING_LABEL_STYLE,
    BTN_WIREFRAME_STYLE,
    DARK_MESSAGEBOX_TITLE_BAR_STYLE,
    DARK_MESSAGEBOX_TITLE_LABEL_STYLE,
    DARK_MESSAGEBOX_CLOSE_BUTTON_STYLE,
    DARK_MESSAGEBOX_CONTENT_WIDGET_STYLE,
    DARK_MESSAGEBOX_TEXT_LABEL_STYLE,
    DARK_MESSAGEBOX_ICON_LABEL_STYLE,
    DARK_MESSAGEBOX_ICON_LABEL_WARNING_STYLE,
    DARK_MESSAGEBOX_OK_BUTTON_STYLE,
    COLOR_BG_MAIN,
    COLOR_BG_PANEL,
    COLOR_BG_SURFACE,
    COLOR_BG_HOVER,
    COLOR_BG_INPUT,
    COLOR_ACCENT,
    COLOR_TEXT,
    COLOR_TEXT_BRIGHT,
    COLOR_TEXT_DIM,
    COLOR_TEXT_SEPIA,
    COLOR_BORDER,
    COLOR_BORDER_ACCENT,
    CHAR_TAB_BAR_STYLE,
    CHAR_TAB_SCROLL_STYLE,
    CHAR_TAB_ACTION_BUTTON_STYLE,
    CHAR_TAB_NO_CHAR_LABEL_STYLE,
    TAB_INACTIVE_CONTAINER_STYLE,
    TAB_INACTIVE_HOVER_CONTAINER_STYLE,
    TAB_ACTIVE_CONTAINER_STYLE,
    TAB_INACTIVE_LABEL_STYLE,
    TAB_INACTIVE_HOVER_LABEL_STYLE,
    TAB_ACTIVE_LABEL_STYLE,
    TAB_DELETE_BUTTON_STYLE,
    CHAR_SORT_DIALOG_ROW_STYLE,
    CHAR_SORT_DIALOG_NAME_LABEL_STYLE,
    CHAR_SORT_DIALOG_ID_LABEL_STYLE,
)

# ==========================================
# Dialog 重定向导入（向后兼容）
# ==========================================
from .dialogs import (
    DarkMessageBox,
    show_error,
    show_warning,
    show_info,
    show_export_complete,
    CharacterPackLoadDialog,
)

# ==========================================
# FileTree 重定向导入（向后兼容）
# ==========================================
from .file_tree import FileTree, NoElideItemDelegate


# ==========================================
# 1. SmoothHoverButton
# ==========================================

class SmoothHoverButton(QPushButton):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(1.0)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity")
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuad)
        self._normal_opacity = 1.0
        self._hover_opacity = 0.92
        self._pressed_opacity = 0.85

    def _animate_to(self, target_opacity: float):
        if self._anim:
            self._anim.stop()
            self._anim.setEndValue(target_opacity)
            self._anim.start(QPropertyAnimation.DeletionPolicy.KeepWhenStopped)

    def mousePressEvent(self, event):
        self._animate_to(self._pressed_opacity)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        target = self._hover_opacity if self.underMouse() else self._normal_opacity
        self._animate_to(target)
        super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._animate_to(self._hover_opacity)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._animate_to(self._normal_opacity)
        super().leaveEvent(event)


# ==========================================
# 2. NoWheelSpinBox
# ==========================================

class NoWheelSpinBox(QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setButtonSymbols(self.ButtonSymbols.NoButtons)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.setDecimals(4)
        self.setStyleSheet(SPINBOX_STYLE)

    def wheelEvent(self, event):
        event.ignore()


# ==========================================
# 2.5 HoverableComboBoxListView - 支持下拉悬停的 QListView
# ==========================================

class HoverableComboBoxListView(QListView):
    """QListView 子类，强制启用鼠标跟踪以支持 ::item:hover 样式。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)


# ==========================================
# 2.6 NoWheelComboBox - 禁止滚轮 + 支持下拉悬停
# ==========================================

class NoWheelComboBox(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        # 设置自定义视图以支持悬停高亮
        view = HoverableComboBoxListView()
        view.setMouseTracking(True)
        self.setView(view)

    def showPopup(self):
        # 每次打开下拉菜单时确保视图启用鼠标跟踪
        view = self.view()
        if view is not None:
            view.setMouseTracking(True)
        super().showPopup()

    def wheelEvent(self, event):
        event.ignore()


# ==========================================
# 3. LoadingAnimationWidget
# ==========================================

class LoadingAnimationWidget(QWidget):
    def __init__(self, parent=None, transparent: bool = False):
        super().__init__(parent)
        self.setFixedSize(256, 10)
        self.loop_duration = 1400
        self._transparent = transparent
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(4)
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._phase_offset = int(self._elapsed.elapsed())

    def _now(self):
        return int(self._elapsed.elapsed())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        outer = QRectF(0.0, 0.0, float(w), float(h))
        clip = QPainterPath()
        clip.addRoundedRect(outer, float(h) * 0.5, float(h) * 0.5)
        painter.setClipPath(clip)
        if not self._transparent:
            painter.fillRect(self.rect(), QColor("#211814"))
        track_color = QColor(255, 255, 255, 25)
        margin = 1
        track_rect = QRectF(margin, margin, w - 2 * margin, h - 2 * margin)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track_color)
        painter.drawRoundedRect(track_rect, h * 0.5, h * 0.5)
        slider_color = QColor("#c56d43")
        t = (self._now() + self._phase_offset) % self.loop_duration
        p = t / float(self.loop_duration)
        p_smooth = p * p * (3.0 - 2.0 * p)
        slider_width_frac = 0.35
        track_w = track_rect.width()
        slider_w = track_w * slider_width_frac
        move_range = track_w + slider_w
        base_x = track_rect.left() + p_smooth * move_range - slider_w
        painter.setBrush(slider_color)
        for offset in (0.0, -move_range):
            x = base_x + offset
            rect = QRectF(x, track_rect.top(), slider_w, track_rect.height())
            painter.drawRoundedRect(rect, h * 0.5, h * 0.5)
        painter.end()


# ==========================================
# 3.5. WireframeButton
# ==========================================

class WireframeButton(SmoothHoverButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self._wireframe_on = True
        self.setObjectName("btn_wireframe")
        self.setStyleSheet(BTN_WIREFRAME_STYLE)

    def set_wireframe_on(self, on: bool):
        self._wireframe_on = bool(on)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()
        cy = rect.center().y()
        cx = rect.left() + 12
        r = 4
        color = QColor("#e07a36")
        if self._wireframe_on:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(cx, cy), r, r)
        else:
            painter.setPen(QPen(color, 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(cx, cy), r, r)
        painter.end()


# ==========================================
# 5. LoadingOverlay
# ==========================================

class LoadingOverlay(QWidget):
    """Loading 遮罩层。

    - small_window=True: 居中小弹窗，圆角 10px
    - small_window=False: 覆盖主窗口的全屏遮罩，圆角 8px（与主窗口一致）
    """
    _CORNER_RADIUS = 8.0

    def __init__(self, parent: QWidget, text: str = "", small_window: bool = False, T=None):
        if not text and T:
            text = T.get("loading_ellipsis", "Loading...")
        elif not text:
            text = "Loading..."
        super().__init__()
        self._parent_window = parent
        self._small_window = small_window
        # 全屏遮罩模式使用 SplashScreen，不会在任务栏显示独立条目，避免图标被覆盖
        if not small_window:
            self.setWindowFlags(
                Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint | Qt.WindowType.CustomizeWindowHint
            )
        else:
            self.setWindowFlags(
                Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.CustomizeWindowHint
            )
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        # 两种模式都启用透明背景，以便绘制圆角
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        pw = parent.geometry()
        if small_window:
            w, h = 420, 140
            x = pw.x() + (pw.width() - w) // 2
            y = pw.y() + (pw.height() - h) // 2
            self.setGeometry(x, y, w, h)
            self.setStyleSheet("QWidget#LoadingOverlayRoot { background-color: transparent; border: none; }")
        else:
            self.setGeometry(pw.x(), pw.y(), pw.width(), pw.height())
            self.setStyleSheet("QWidget#LoadingOverlayRoot { background-color: transparent; border: none; }")
        self.setObjectName("LoadingOverlayRoot")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if small_window:
            layout.setContentsMargins(24, 20, 24, 20)
        else:
            layout.setContentsMargins(0, 0, 0, 0)
        self.animation_widget = LoadingAnimationWidget(transparent=True)
        layout.addWidget(self.animation_widget, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.label = QLabel(text)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.label.setStyleSheet(LOADING_LABEL_STYLE)
        layout.addWidget(self.label)
        self._closing = False
        self.show()
        self.raise_()
        QTimer.singleShot(0, lambda: (self.update(), self.animation_widget.update()))

    def mousePressEvent(self, event):
        """全屏模式下，将鼠标事件传递给父窗口，避免完全阻断交互。"""
        if not self._small_window:
            try:
                global_pos = self.mapToGlobal(event.pos())
                from PyQt6.QtGui import QMouseEvent
                mapped_event = QMouseEvent(
                    event.type(),
                    self._parent_window.mapFromGlobal(global_pos),
                    global_pos,
                    event.button(),
                    event.buttons(),
                    event.modifiers(),
                )
                self._parent_window.mousePressEvent(mapped_event)
                return
            except Exception:
                pass
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self._small_window:
            try:
                global_pos = self.mapToGlobal(event.pos())
                from PyQt6.QtGui import QMouseEvent
                mapped_event = QMouseEvent(
                    event.type(),
                    self._parent_window.mapFromGlobal(global_pos),
                    global_pos,
                    event.button(),
                    event.buttons(),
                    event.modifiers(),
                )
                self._parent_window.mouseMoveEvent(mapped_event)
                return
            except Exception:
                pass
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if not self._small_window:
            try:
                global_pos = self.mapToGlobal(event.pos())
                from PyQt6.QtGui import QMouseEvent
                mapped_event = QMouseEvent(
                    event.type(),
                    self._parent_window.mapFromGlobal(global_pos),
                    global_pos,
                    event.button(),
                    event.buttons(),
                    event.modifiers(),
                )
                self._parent_window.mouseReleaseEvent(mapped_event)
                return
            except Exception:
                pass
        super().mouseReleaseEvent(event)

    def close(self, on_ready_callback=None):
        if getattr(self, "_closing", False):
            return
        self._closing = True
        def do_hide():
            try:
                self.hide()
            except Exception:
                pass
            try:
                self.deleteLater()
            except Exception:
                pass
        if callable(on_ready_callback):
            try:
                on_ready_callback()
            except Exception:
                pass
            QTimer.singleShot(120, do_hide)
        else:
            do_hide()
        QTimer.singleShot(2000, do_hide)

    def resizeEvent(self, event):
        if not self._small_window and self._parent_window and self._parent_window.isVisible():
            geo = self._parent_window.geometry()
            self.setGeometry(geo)
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._small_window:
            radius = 10.0
            rect = QRectF(self.rect())
            path = QPainterPath()
            path.addRoundedRect(rect, radius, radius)
            painter.fillPath(path, QColor(COLOR_BG_MAIN))
            painter.setPen(QPen(QColor(COLOR_BORDER), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
        else:
            # 全屏模式：使用与主界面相同的背景色 + 圆角
            radius = self._CORNER_RADIUS
            rect = QRectF(self.rect())
            path = QPainterPath()
            path.addRoundedRect(rect, radius, radius)
            painter.fillPath(path, QColor(COLOR_BG_MAIN))
        painter.end()


# ==========================================
# Character Tab Bar
# ==========================================

class _TabHoverEventFilter(QObject):
    def __init__(self, container: QWidget, name_label: QLabel, stacked_widget, tab_index: int, delete_btn: QPushButton = None):
        super().__init__(container)
        self._container = container
        self._name_label = name_label
        self._stacked_widget = stacked_widget
        self._tab_index = tab_index
        self._delete_btn = delete_btn

    def eventFilter(self, obj, event) -> bool:
        et = event.type()
        if et == QEvent.Type.Enter:
            self._apply_style(True, True)
        elif et == QEvent.Type.Leave:
            self._apply_style(False, True)
        return False

    def _apply_style(self, is_hover: bool, restore_btn: bool = True):
        try:
            idx = self._stacked_widget.currentIndex()
            is_active = (idx == self._tab_index)
            if is_active:
                self._container.setStyleSheet(TAB_ACTIVE_CONTAINER_STYLE)
                self._name_label.setStyleSheet(TAB_ACTIVE_LABEL_STYLE)
            elif is_hover:
                self._container.setStyleSheet(TAB_INACTIVE_HOVER_CONTAINER_STYLE)
                self._name_label.setStyleSheet(TAB_INACTIVE_HOVER_LABEL_STYLE)
            else:
                self._container.setStyleSheet(TAB_INACTIVE_CONTAINER_STYLE)
                self._name_label.setStyleSheet(TAB_INACTIVE_LABEL_STYLE)
            if restore_btn and self._delete_btn is not None:
                self._delete_btn.setStyleSheet(TAB_DELETE_BUTTON_STYLE)
                self._delete_btn.setFont(QFont("Microsoft YaHei", 10))
        except RuntimeError:
            pass


def _apply_tab_styles(tab_buttons: list, active_index: int):
    for info in tab_buttons:
        container = info["container"]
        label = info["label"]
        idx = info["index"]
        is_active = (idx == active_index)
        if is_active:
            container.setStyleSheet(TAB_ACTIVE_CONTAINER_STYLE)
            label.setStyleSheet(TAB_ACTIVE_LABEL_STYLE)
        else:
            container.setStyleSheet(TAB_INACTIVE_CONTAINER_STYLE)
            label.setStyleSheet(TAB_INACTIVE_LABEL_STYLE)


def _ensure_tab_scroll_widget_size(scroll_widget: QWidget):
    min_w = 0
    layout = scroll_widget.layout()
    if layout:
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item and item.widget():
                min_w += item.widget().sizeHint().width()
    scroll_widget.setMinimumWidth(min_w)
    scroll_widget.setMinimumHeight(28)


class CharacterTabBar(QWidget):
    TAB_BAR_HEIGHT = 40
    char_selected = pyqtSignal(str)
    char_add_requested = pyqtSignal()
    char_delete_requested = pyqtSignal(str)
    char_sort_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active_char_id: Optional[str] = None
        self._active_index: int = 0
        self.setObjectName("CharTabBar")
        self.setStyleSheet(CHAR_TAB_BAR_STYLE)
        self.setFixedHeight(self.TAB_BAR_HEIGHT)
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("CharTabScroll")
        self._scroll.setStyleSheet(CHAR_TAB_SCROLL_STYLE)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_widget = _TabScrollWidget(min_height=28)
        self._tab_button_layout = QHBoxLayout(self._scroll_widget)
        self._tab_button_layout.setContentsMargins(8, 2, 8, 2)
        self._tab_button_layout.setSpacing(2)
        self._tab_button_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._scroll.setWidget(self._scroll_widget)
        main_layout.addWidget(self._scroll, stretch=1)
        self._btn_add = QPushButton("+")
        self._btn_add.setObjectName("btn_base_secondary")
        self._btn_add.setFixedSize(28, 28)
        self._btn_add.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_add.setToolTip("Add Character")
        self._btn_add.clicked.connect(self.char_add_requested.emit)
        self._btn_add.setVisible(False)
        self._btn_sort = QPushButton("\u21CB")
        self._btn_sort.setObjectName("btn_base_secondary")
        self._btn_sort.setFixedSize(28, 28)
        self._btn_sort.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_sort.setToolTip("Sort Characters")
        self._btn_sort.clicked.connect(self.char_sort_requested.emit)
        self._btn_sort.setVisible(False)
        self._tab_buttons: list[dict] = []
        QTimer.singleShot(200, self._ensure_scroll_size)

    def set_characters(self, characters: dict, active_char_id: str):
        self._active_char_id = active_char_id
        active_index = 0
        if characters:
            for i, char_id in enumerate(characters.keys()):
                if char_id == active_char_id:
                    active_index = i
                    break
        for tab_info in self._tab_buttons:
            container = tab_info.get("container")
            if container:
                container.deleteLater()
        self._tab_buttons.clear()
        self._tab_button_layout.removeWidget(self._btn_add)
        self._tab_button_layout.removeWidget(self._btn_sort)
        while self._tab_button_layout.count() > 0:
            item = self._tab_button_layout.takeAt(0)
            if item and item.widget():
                item.widget().deleteLater()
        if not characters:
            label = QLabel("No character loaded")
            label.setObjectName("CharTabNoCharLabel")
            label.setStyleSheet(CHAR_TAB_NO_CHAR_LABEL_STYLE)
            self._tab_button_layout.addWidget(label)
            self._tab_button_layout.addStretch(1)
            self._ensure_scroll_size()
            return
        for i, (char_id, info) in enumerate(characters.items()):
            display_name = info.get("display_name", char_id)
            is_active = (i == active_index)
            self._build_tab(char_id, display_name, i, is_active)
        self._btn_add.setVisible(True)
        self._btn_sort.setVisible(True)
        self._tab_button_layout.addWidget(self._btn_add)
        self._tab_button_layout.addWidget(self._btn_sort)
        self._tab_button_layout.addStretch(1)
        self._update_stacked_proxy_index(active_index)
        QTimer.singleShot(150, self._ensure_scroll_size)

    def _build_tab(self, char_id: str, display_name: str, index: int, is_active: bool) -> int:
        from core.config_manager import ConfigManager
        is_ws = ConfigManager.is_workspace(char_id)
        container = QWidget()
        container.setCursor(Qt.CursorShape.PointingHandCursor)
        container_layout = QHBoxLayout(container)
        container_layout.setContentsMargins(4, 4, 4, 4)
        container_layout.setSpacing(4)
        name_label = QLabel(display_name)
        name_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        del_btn = None
        container_layout.addWidget(name_label, stretch=1)
        if not is_ws:
            del_btn = QPushButton("×")
            del_btn.setObjectName("tab_close_btn")
            del_btn.setFixedSize(16, 16)
            del_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            del_btn.setToolTip("Delete character")
            del_btn.setProperty("_tab_char_id", char_id)
            del_btn.clicked.connect(lambda checked=False, cid=char_id: self.char_delete_requested.emit(cid))
            container_layout.addWidget(del_btn)
        hover_filter = _TabHoverEventFilter(container, name_label, self._stacked_widget_proxy, index, delete_btn=del_btn)
        container.installEventFilter(hover_filter)
        click_filter = _ClickEventFilter(container, lambda cid=char_id: self._on_char_clicked(cid))
        container.installEventFilter(click_filter)
        name_label.installEventFilter(click_filter)
        self._tab_button_layout.addWidget(container, stretch=0)
        self._tab_buttons.append({
            "container": container, "label": name_label,
            "index": index, "char_id": char_id, "hover_filter": hover_filter,
        })
        if is_active:
            container.setStyleSheet(TAB_ACTIVE_CONTAINER_STYLE)
            name_label.setStyleSheet(TAB_ACTIVE_LABEL_STYLE)
        else:
            container.setStyleSheet(TAB_INACTIVE_CONTAINER_STYLE)
            name_label.setStyleSheet(TAB_INACTIVE_LABEL_STYLE)
        if del_btn is not None:
            del_btn.setStyleSheet(TAB_DELETE_BUTTON_STYLE)
            del_btn.setFont(QFont("Microsoft YaHei", 10))
        return index

    def _on_char_clicked(self, char_id: str):
        for i, info in enumerate(self._tab_buttons):
            is_active = (info["char_id"] == char_id)
            if is_active:
                info["container"].setStyleSheet(TAB_ACTIVE_CONTAINER_STYLE)
                info["label"].setStyleSheet(TAB_ACTIVE_LABEL_STYLE)
            else:
                info["container"].setStyleSheet(TAB_INACTIVE_CONTAINER_STYLE)
                info["label"].setStyleSheet(TAB_INACTIVE_LABEL_STYLE)
            for child in info["container"].findChildren(QPushButton):
                if child.objectName() == "tab_close_btn":
                    child.setStyleSheet(TAB_DELETE_BUTTON_STYLE)
                    child.setFont(QFont("Microsoft YaHei", 10))
        self._active_char_id = char_id
        self.char_selected.emit(char_id)

    def _ensure_scroll_size(self):
        _ensure_tab_scroll_widget_size(self._scroll_widget)
        self._scroll_widget.updateGeometry()

    @property
    def _stacked_widget_proxy(self) -> '_StackedWidgetProxy':
        if not hasattr(self, "_stacked_proxy"):
            self._stacked_proxy = _StackedWidgetProxy(self._active_index)
        return self._stacked_proxy

    def _update_stacked_proxy_index(self, index: int):
        if hasattr(self, "_stacked_proxy"):
            self._stacked_proxy._current_index = index

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(50, self._ensure_scroll_size)


class _StackedWidgetProxy:
    def __init__(self, initial_index: int = 0):
        self._current_index = initial_index

    def currentIndex(self) -> int:
        return self._current_index


class _TabScrollWidget(QWidget):
    def __init__(self, min_height: int = 32, parent=None):
        super().__init__(parent)
        self._min_height = min_height
        self.setAutoFillBackground(False)
        self.setStyleSheet("background: transparent;")

    def sizeHint(self):
        hint = super().sizeHint()
        hint.setHeight(self._min_height)
        return hint

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setHeight(self._min_height)
        return hint


class _ClickEventFilter(QObject):
    def __init__(self, parent: QWidget, on_click: Callable):
        super().__init__(parent)
        self._parent = parent
        self._on_click = on_click

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                from PyQt6.QtGui import QMouseEvent
                if isinstance(event, QMouseEvent):
                    pos = event.pos()
                    for child in self._parent.findChildren(QPushButton):
                        if child.isVisible() and child.rect().contains(pos):
                            return False
                self._on_click()
                return True
        return False


from gui.sort_dialog import CharacterSortDialog, CharacterSortRow


# ==========================================
# CollapsibleGroupBox - 可折叠的 QGroupBox
# ==========================================

class CollapsibleGroupBox(QWidget):
    """可折叠的 QGroupBox，替代 PyQt6 中不可用的 setCollapsible API。

    通过点击标题栏切换展开/折叠状态，并显示方向箭头指示器。
    默认折叠时不占用空间，卡片自然排列。
    """

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self._collapsed = True  # 默认折叠
        self._title = title
        self._content_layout = None

        # 外层垂直布局（不使用 stretch，让折叠时不占空间）
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 标题栏（可点击切换折叠）
        self._title_container = QWidget()
        self._title_container.setFixedHeight(32)
        self._title_container.setCursor(Qt.CursorShape.PointingHandCursor)

        title_layout = QHBoxLayout(self._title_container)
        title_layout.setContentsMargins(10, 0, 10, 0)
        title_layout.setSpacing(6)

        # 箭头指示器
        self._arrow_label = QLabel("\u25B6")  # 右三角（折叠状态）
        self._arrow_label.setFixedWidth(12)
        self._arrow_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_layout.addWidget(self._arrow_label)

        # 标题文字
        self._title_label = QLabel(title)
        self._title_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        title_layout.addWidget(self._title_label, stretch=1)

        self._title_container.mousePressEvent = self._toggle_collapse

        main_layout.addWidget(self._title_container)

        # 内容容器（不预先设置布局，由 layout() 方法创建）
        self._content_container = QWidget()
        main_layout.addWidget(self._content_container)

        self._update_arrow()
        # 默认折叠：直接隐藏内容并设置策略
        self._content_container.hide()
        self._collapsed = True

    def sizeHint(self):
        """返回折叠或展开状态下的尺寸提示。"""
        if self._collapsed:
            return QSize(200, 32)
        return super().sizeHint()

    def minimumSizeHint(self):
        """返回折叠或展开状态下的最小尺寸提示。"""
        if self._collapsed:
            return QSize(0, 32)
        return super().minimumSizeHint()

    def _toggle_collapse(self, event):
        self._collapsed = not self._collapsed
        if self._collapsed:
            self._content_container.hide()
        else:
            self._content_container.show()
        self._update_arrow()
        self.updateGeometry()

    def _update_arrow(self):
        self._arrow_label.setText("\u25BC" if not self._collapsed else "\u25B6")

    def setCollapsed(self, collapsed: bool):
        self._collapsed = collapsed
        if collapsed:
            self._content_container.hide()
        else:
            self._content_container.show()
        self._update_arrow()
        self.updateGeometry()

    def isCollapsed(self) -> bool:
        return self._collapsed

    def layout(self) -> QVBoxLayout:
        """返回内容区域的布局，供外部添加控件。"""
        if self._content_layout is None:
            self._content_layout = QVBoxLayout(self._content_container)
            self._content_layout.setContentsMargins(8, 10, 8, 8)
            self._content_layout.setSpacing(6)
        return self._content_layout