"""
Body Slider Outfitter - 弹窗无边框窗口管理 Mixin

职责：
- 为 QDialog 子类提供 Win11 自带的窗口渲染（系统级圆角 + 阴影）。
- 统一的自定义标题栏（带关闭按钮、可拖拽）。
- 边缘拖拽调整窗口大小（与主窗口一致的交互体验）。
- 所有视觉样式从 gui.styles 统一引用。

关键原理：
- 不使用 WA_TranslucentBackground（会阻止 DWM 系统级效果）。
- 通过 DwmSetWindowAttribute + DWMWA_WINDOW_CORNER_PREFERENCE = DWMWCP_ROUND
  让 Win11 DWM 渲染圆角和阴影。
- 自定义标题栏 + 仅标题栏区域支持拖拽。
- 边缘区域（默认 8px）支持拖拽调整窗口大小。
"""

import ctypes
import logging
from ctypes import wintypes
from typing import Optional

from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from PyQt6.QtCore import (
    QEvent,
    QObject,
    QPoint,
    QRect,
    QTimer,
    Qt,
)
from PyQt6.QtGui import QMouseEvent, QCursor

from .styles import (
    DIALOG_TITLE_BAR_STYLE,
    DIALOG_TITLE_LABEL_STYLE,
    DIALOG_CLOSE_BUTTON_STYLE,
)

logger = logging.getLogger(__name__)


# ==========================================
# _DialogDragFilter - 标题栏拖动 + 边缘调整大小事件过滤器
# ==========================================

class _DialogDragFilter(QObject):
    """
    安装到 title_bar 上的事件过滤器：
    - 仅通过标题栏拖动窗口（不消费事件，让 dialog 的 mousePressEvent 也能收到）
    """

    def __init__(self, dialog: "QDialog"):
        super().__init__(dialog)
        self._dialog = dialog
        self._drag_pos: Optional[QPoint] = None

    def eventFilter(self, obj, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonPress:
            me = event  # type: ignore
            if hasattr(me, "button") and me.button() == Qt.MouseButton.LeftButton:
                # 设置拖拽起始位置，但不消费事件
                # 让 dialog 的 mousePressEvent 也能收到，以便处理边缘调整大小
                self._drag_pos = me.globalPosition().toPoint() - self._dialog.frameGeometry().topLeft()
        elif event.type() == QEvent.Type.MouseMove:
            me = event  # type: ignore
            # 如果 dialog 正在调整大小，不处理拖动
            if getattr(self._dialog, "_resizing", False):
                return super().eventFilter(obj, event)
            if self._drag_pos is not None and me.buttons() & Qt.MouseButton.LeftButton:
                self._dialog.move(me.globalPosition().toPoint() - self._drag_pos)
        elif event.type() == QEvent.Type.MouseButtonRelease:
            self._drag_pos = None

        return super().eventFilter(obj, event)


# ==========================================
# _DialogTitleBar - 弹窗统一标题栏
# ==========================================

class _DialogTitleBar(QWidget):
    """
    弹窗统一的自定义标题栏。
    包含：标题标签 + 拉伸 + 关闭按钮。
    高度 32px，风格与主窗口标题栏一致但更精简。
    """

    def __init__(self, title: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("customTitleBar")
        self.setFixedHeight(32)
        self.setStyleSheet(DIALOG_TITLE_BAR_STYLE)
        # 无边框窗口中 QWidget 默认不绘制背景，需要显式开启
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 6, 0)
        layout.setSpacing(6)

        title_label = QLabel(title)
        title_label.setStyleSheet(DIALOG_TITLE_LABEL_STYLE)
        layout.addWidget(title_label)
        layout.addStretch()

        close_btn = QPushButton("\u2715")
        close_btn.setFixedSize(36, 26)
        close_btn.setStyleSheet(DIALOG_CLOSE_BUTTON_STYLE)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self._close)
        layout.addWidget(close_btn)

    def _close(self):
        win = self.window()
        if win:
            win.close()


# ==========================================
# DialogFramelessMixin - 弹窗无边框 Mixin
# ==========================================

class DialogFramelessMixin:
    """
    用于 QDialog 子类的无边框窗口 Mixin：
    - Win11 系统级圆角 + 阴影（通过 DWM API）。
    - 自定义标题栏（仅标题栏可拖拽）。
    - 边缘区域支持拖拽调整窗口大小。
    - 不使用 WA_TranslucentBackground，保留 DWM 效果。
    - 首次显示时强制父窗口正确激活，避免主窗口消失。

    使用方式：
        class MyDialog(DialogFramelessMixin, QDialog):
            def __init__(self, parent=None):
                super().__init__(parent)
                self._init_dialog_frameless("Dialog Title")
                # ... build your UI into main_layout ...
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 调整大小相关状态
        self._resize_margin = 8
        self._resizing = False
        self._resize_edge: Optional[str] = None
        self._resize_start_global = QPoint()
        self._resize_start_geom = QRect()
        # 边缘光标定时器
        self._cursor_timer = QTimer(self)
        self._cursor_timer.setInterval(30)
        self._cursor_timer.timeout.connect(self._update_edge_cursor)
        self._cursor_timer.start()

    def showEvent(self, event) -> None:
        """
        弹窗显示时处理 DWM 圆角和父窗口激活。

        解决首次弹窗时主窗口消失/渲染不完整的问题：
        1. DWM 圆角延迟到 showEvent 应用（确保 HWND 已准备好）
        2. 应用后调用 DwmFlush 强制 DWM 完成所有挂起的合成
        3. 使用 RedrawWindow + SetForegroundWindow 强制父窗口重新进入合成队列
        """
        super().showEvent(event)

        parent = self.parent()

        # 延迟应用 DWM 圆角（确保 HWND 已准备好）
        if not getattr(self, "_dwm_corners_applied", False):
            self._apply_win11_rounded_corners()
            self._dwm_corners_applied = True
            # 强制 DWM 立即完成所有挂起的合成操作
            try:
                ctypes.windll.dwmapi.DwmFlush()
            except Exception:
                pass

        if parent is None:
            return
        try:
            if parent.isVisible():
                # 使用 Win32 RedrawWindow 强制父窗口完全重绘
                self._force_parent_redraw()
                # 强制父窗口成为前台窗口（触发 DWM 重新合成）
                user32 = ctypes.windll.user32
                parent_hwnd = int(parent.winId())
                user32.SetForegroundWindow(wintypes.HWND(parent_hwnd))
                # 短暂延迟后恢复弹窗到前台
                from PyQt6.QtCore import QTimer
                QTimer.singleShot(10, lambda: self.raise_())
                QTimer.singleShot(10, lambda: self.activateWindow())
        except Exception:
            pass

    def _force_parent_redraw(self):
        """
        使用 Win32 RedrawWindow API 强制父窗口完全重绘。

        RDW_INVALIDATE | RDW_UPDATENOW | RDW_ALLCHILDREN | RDW_FRAME
        强制重绘整个窗口（包括非客户区和子窗口），确保 DWM 重新合成。
        """
        try:
            parent_hwnd = int(self.parent().winId())
            user32 = ctypes.windll.user32
            # RedrawWindow flags
            RDW_INVALIDATE  = 0x0001
            RDW_UPDATENOW   = 0x0100
            RDW_ALLCHILDREN = 0x0008
            RDW_FRAME       = 0x0040
            user32.RedrawWindow(
                wintypes.HWND(parent_hwnd),
                None,  # lprcUpdate - NULL means entire window
                None,  # hrgnUpdate
                RDW_INVALIDATE | RDW_UPDATENOW | RDW_ALLCHILDREN | RDW_FRAME,
            )
        except Exception as e:
            logger.debug("Failed to force parent redraw: %s", e)

    def _init_dialog_frameless(self, title: str) -> QWidget:
        """
        在子类 __init__ 中调用，完成弹窗无边框初始化。
        返回主布局（QVBoxLayout），调用者往里面添加内容。

        注意：DWM 圆角应用已移至 showEvent 中，确保 HWND 已准备好。
        """
        # 窗口标志：Dialog + 无边框（完全移除系统标题栏）
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
        )
        # 不设置 WA_TranslucentBackground，保留 DWM 系统级效果
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setModal(True)
        self.setMouseTracking(True)

        # 标记 DWM 圆角尚未应用
        self._dwm_corners_applied = False

        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 创建自定义标题栏
        self._title_bar = _DialogTitleBar(title)
        main_layout.addWidget(self._title_bar)

        # 安装事件过滤器到标题栏（仅标题栏可拖拽窗口）
        self._title_bar_drag_filter = _DialogDragFilter(self)
        self._title_bar.installEventFilter(self._title_bar_drag_filter)

        return main_layout

    def _apply_win11_rounded_corners(self):
        """
        通过 DWM API 让 Win11 系统级渲染圆角和阴影。
        与主窗口的 _apply_win11_rounded_corners 逻辑一致。
        """
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            DWMWA_WINDOW_CORNER_PREFERENCE = 33
            DWMWCP_ROUND = 2
            preference = wintypes.DWORD(DWMWCP_ROUND)
            dwm.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ctypes.byref(preference),
                ctypes.sizeof(preference),
            )
        except Exception as e:
            logger.debug("Failed to set DWM rounded corners for dialog: %s", e)

    # ---------- 鼠标事件（边缘调整大小 + 拖动） ----------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """鼠标按下：检测边缘调整大小或开始拖动。"""
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            edge = self._edge_at(pos)

            if edge:
                # 边缘区域：开始调整大小
                self._resizing = True
                self._resize_edge = edge
                self._resize_start_global = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
                self.setCursor(self._cursor_for_edge(edge))
            else:
                # 非边缘区域：开始拖动（由 _DialogDragFilter 处理）
                self._resizing = False
                self._resize_edge = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """鼠标移动：如果正在调整大小，更新几何。"""
        # 拖动由 _DialogDragFilter 处理
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """鼠标释放：结束调整大小或拖动。"""
        if event.button() == Qt.MouseButton.LeftButton:
            if self._resizing:
                self._resizing = False
                self._resize_edge = None
                self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseReleaseEvent(event)

    # ---------- 边缘检测 ----------

    def _edge_at(self, pos: QPoint) -> Optional[str]:
        """检测鼠标是否在可调整大小的边缘区域。"""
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
        """根据边缘返回对应的调整大小光标。"""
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
        """定时器回调：更新边缘光标或执行调整大小。"""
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