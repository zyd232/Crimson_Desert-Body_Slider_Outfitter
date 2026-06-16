"""
Body Slider Outfitter - BatchProgressDialog

Batch process progress dialog:
- Draggable frameless dialog with Win11 native DWM rounded corners + shadow.
- Real QProgressBar.
- OK button is disabled (grayed out) while processing; enabled when done.
- Cancel button allows user to stop batch processing.
- Open Folder button on the right; enabled only after completion.
- Does not auto-close when done; user must click OK.
- Visual style references Body Slider's LoadingOverlay, but as a small, centered dialog.
- Uses DialogFramelessMixin for Win11 native window rendering.
"""

from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
    QProgressBar,
)
from PyQt6.QtCore import Qt, pyqtSignal

from .dialog_helper import DialogFramelessMixin
from .styles import (
    BATCH_PROGRESS_BG_STYLE,
    BATCH_PROGRESS_TITLE_STYLE,
    BATCH_PROGRESS_INFO_STYLE,
    BATCH_PROGRESS_COUNT_STYLE,
    BATCH_PROGRESS_OK_STYLE,
    BATCH_PROGRESS_CANCEL_STYLE,
    BATCH_PROGRESS_OPEN_FOLDER_STYLE,
    BATCH_PROGRESS_BAR_STYLE,
)


class BatchProgressDialog(DialogFramelessMixin, QDialog):
    """
    小型进度对话框，风格参考 LoadingOverlay：
    - 深色背景
    - Win11 系统级圆角 + 阴影（DialogFramelessMixin）
    - 自定义标题栏（可拖拽）
    - 顶部标题
    - 中间说明文本
    - 真实进度条 + 进度计数
    - 底部 OK + Open Folder + Cancel 按钮
    - OK / Open Folder 在批处理期间发灰不可点，完成后恢复可点
    - Cancel 用于中断批处理
    """

    # Signals
    cancel_requested = pyqtSignal()
    open_folder_requested = pyqtSignal()

    def __init__(self, parent=None, T=None):
        super().__init__(parent)
        self.T = T or {}

        # 使用 DialogFramelessMixin 初始化（无边框 + 自定义标题栏 + DWM 圆角）
        title_text = self.T.get("progress_title", "Batch Progress")
        self._init_dialog_frameless(title_text)
        self.setModal(True)
        self.setMinimumSize(380, 180)

        # Cancellation flag (for callers to check)
        self._cancelled = False

        # 获取主布局（标题栏已添加）
        main_layout = self.layout()

        # Inner card (rounded)
        card = QWidget(self)
        card.setStyleSheet(BATCH_PROGRESS_BG_STYLE)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 12)
        card_layout.setSpacing(8)

        # Info
        self.info_label = QLabel(self.T.get("progress_label", "Processing outfits..."))
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet(BATCH_PROGRESS_INFO_STYLE)
        card_layout.addWidget(self.info_label)

        # Real progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet(BATCH_PROGRESS_BAR_STYLE)
        card_layout.addWidget(self.progress_bar)

        # Count label (below progress bar)
        self.count_label = QLabel()
        self.count_label.setStyleSheet(BATCH_PROGRESS_COUNT_STYLE)
        self.update_count(0, 0)
        card_layout.addWidget(self.count_label)

        # Buttons: OK (left) + Cancel (middle) + Open Folder (right)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        # OK button (initially disabled; enabled when batch is done)
        ok_btn = QPushButton(self.T.get("progress_btn", "OK"))
        ok_btn.setObjectName("btn_dialog_primary")
        ok_btn.setFixedSize(110, 32)
        ok_btn.setStyleSheet(BATCH_PROGRESS_OK_STYLE)
        ok_btn.setEnabled(False)
        ok_btn.clicked.connect(self.accept)
        btn_layout.addWidget(ok_btn)

        # Cancel button
        cancel_btn = QPushButton(self.T.get("progress_btn_cancel", "Cancel"))
        cancel_btn.setObjectName("btn_dialog_cancel")
        cancel_btn.setFixedSize(110, 32)
        cancel_btn.setStyleSheet(BATCH_PROGRESS_CANCEL_STYLE)
        cancel_btn.clicked.connect(self._on_cancel)
        btn_layout.addWidget(cancel_btn)

        # Open Folder button (initially disabled; enabled when batch is done)
        open_folder_btn = QPushButton(self.T.get("progress_btn_open_folder", "Open Folder"))
        open_folder_btn.setObjectName("btn_dialog_open_folder")
        open_folder_btn.setFixedSize(110, 32)
        open_folder_btn.setStyleSheet(BATCH_PROGRESS_OPEN_FOLDER_STYLE)
        open_folder_btn.setEnabled(False)
        open_folder_btn.clicked.connect(self._on_open_folder)
        btn_layout.addWidget(open_folder_btn)

        card_layout.addLayout(btn_layout)

        # Store references for external control
        self.ok_button = ok_btn
        self.cancel_button = cancel_btn
        self.open_folder_button = open_folder_btn

        main_layout.addWidget(card)

    def _on_cancel(self):
        """
        User clicked Cancel:
        - Set cancelled flag
        - Emit signal so caller can stop processing
        - Disable cancel button to prevent repeated clicks
        """
        if not self._cancelled:
            self._cancelled = True
            self.cancel_button.setEnabled(False)
            self.cancel_requested.emit()

    def _on_open_folder(self):
        """
        User clicked Open Folder:
        - Emit signal so caller can open the folder (e.g., zip directory).
        """
        self.open_folder_requested.emit()

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled

    def set_busy(self, busy: bool):
        """
        Call from orchestrator/main_window:
        - busy=True: OK/Open Folder disabled (grayed), Cancel enabled
        - busy=False: OK/Open Folder enabled, Cancel disabled (batch done)
        """
        self.ok_button.setEnabled(not busy)
        self.open_folder_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)

    def update_count(self, current: int, total: int):
        # Update progress bar
        if total > 0:
            value = int(current * 100 / total)
            self.progress_bar.setValue(value)
        elif total == 0 and current == 0:
            # No tasks remaining: show 100% (all done), but keep 0/0 text
            self.progress_bar.setValue(100)
        else:
            self.progress_bar.setValue(0)

        # Update count text (always reflect actual current/total, including 0/0)
        text = (
            self.T.get("progress_count", "{current}/{total} completed")
            .format(current=current, total=total)
        )
        self.count_label.setText(text)