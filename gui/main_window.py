"""
Body Slider Outfitter - 主窗口模块

职责：
- 构建主窗口 UI 结构（无边框、标题栏、Loading、四列面板）。
- 不写死样式：所有样式从 gui.styles 统一获取。
- 与 Body Slider Pro 风格对齐。
- 集成多语言（T）支持，文本通过 self.T[key] 获取。
- 启动时：先显示独立 Loading 窗口，再显示主窗口，避免空窗口闪烁。
"""

import os
import sys
import shutil
import logging
import ctypes
import re
import subprocess
import json
from typing import Optional
from ctypes import wintypes

import numpy as np

from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QSplitter,
    QScrollArea,
    QLabel,
    QPushButton,
    QFileDialog,
    QDoubleSpinBox,
    QSpinBox,
    QComboBox,
    QLineEdit,
    QFrame,
    QGroupBox,
    QCheckBox,
    QDialog,
    QMessageBox,
    QListWidget,
    QListWidgetItem,
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, pyqtSlot, QMargins, QCoreApplication, QRegularExpression,
    QObject, QEvent, QThread, QRunnable, QThreadPool, QProcess,
)
from PyQt6.QtGui import QRegularExpressionValidator, QIcon

from core.orchestrator import OutfitterOrchestrator
from core.outfit_index import OutfitIndexManager
from core.character_pack_importer import (
    validate_character_pack,
    import_character_pack,
    get_paths_to_clean,
    CharacterPackError,
)
from core.character_manager import CharacterManager
from core.orchestrator import build_penetration_fix_output_path
from core.i18n import (
    scan_available_languages,
    TranslationProxy,
    LanguageConfig,
)
from core.config_manager import ConfigManager
from core.version import get_version
from .window_manager import FramelessWindowMixin
from .styles import (
    STYLE_SHEET,
    BTN_PRIMARY_STYLE,
    BTN_PRIMARY_GREEN_STYLE,
    BTN_SECONDARY_STYLE,
    BTN_RESET_CAM_STYLE,
    BTN_DELETE_PF_STYLE,
    PATH_INPUT_READONLY_STYLE,
    SECTION_TITLE_STYLE,
    SECTION_SEPARATOR_STYLE,
    HINT_LABEL_STYLE,
    STATUS_LABEL_STYLE,
    PF_DESCRIPTION_LABEL_STYLE,
    VIEWER_BOTTOM_BAR_STYLE,
    PARAM_HINT_LABEL_STYLE,
    PARAM_INPUT_STYLE,
    DEFORM_ALGO_COMBO_STYLE,
    apply_gray_style,
    CONFIRM_DIALOG_TITLE_BAR_STYLE,
    CONFIRM_DIALOG_TITLE_LABEL_STYLE,
    CONFIRM_DIALOG_CLOSE_BUTTON_STYLE,
    CONFIRM_DIALOG_CONTENT_WIDGET_STYLE,
    CONFIRM_DIALOG_TEXT_LABEL_STYLE,
    CONFIRM_DIALOG_OK_BUTTON_STYLE,
    CONFIRM_DIALOG_CANCEL_BUTTON_STYLE,
    CONFIRM_DIALOG_PATH_LIST_STYLE,
    CONFIRM_DIALOG_PATH_LABEL_STYLE,
    COLOR_BG_SURFACE,
)
from .components import (
    LoadingOverlay,
    LoadingAnimationWidget,
    SmoothHoverButton,
    NoWheelSpinBox,
    NoWheelComboBox,
    WireframeButton,
)
from .batch_progress_dialog import BatchProgressDialog
from .queue_panel import OutfitQueueTree
from .mesh_viewer import MeshViewer
from .components import CharacterTabBar

logger = logging.getLogger(__name__)

LABEL_WIDTH_LEFT = 90
BUTTON_HEIGHT_INPUT = 28


class IntegerOnlyLineEdit(QLineEdit):
    """
    只允许输入 >=1 的整数的输入框。
    - 禁止粘贴/输入非正整数。
    - 空内容或不合法内容在取值时回退到 1。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        regex = QRegularExpression(r"^[1-9]\d*$")
        validator = QRegularExpressionValidator(regex, self)
        self.setValidator(validator)

    def get_value(self, default: int = 1) -> int:
        text = self.text().strip()
        try:
            v = int(text)
            return v if v >= 1 else default
        except (ValueError, TypeError):
            return default


class RightPanelRepaintFilter(QObject):
    """
    Event filter used on the right panel's QScrollArea, its viewport,
    and its content widget to force repaint on resize/scroll-related
    events, preventing buttons from partially disappearing or shifting
    until hovered.
    """

    GEOMETRY_RELATED_TYPES = {
        QEvent.Type.Resize,
        QEvent.Type.Move,
        QEvent.Type.Polish,
        QEvent.Type.LayoutRequest,
    }

    def __init__(self, main_window: 'OutfitterMainWindow'):
        super().__init__()
        self.main_window = main_window

    def eventFilter(self, obj, event):
        t = event.type()
        if t in self.GEOMETRY_RELATED_TYPES:
            self.main_window._force_right_panel_repaint()
        return False


class OutfitterMainWindow(QMainWindow, FramelessWindowMixin):
    process_finished = pyqtSignal(bool)

    def __init__(self):
        super().__init__()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )

        # Basic dirs
        # Use exe directory for external data (language/, config.json, char_config/, etc.)
        # _MEIPASS is only for bundled internal resources (icon, etc.)
        if getattr(sys, "frozen", False):
            self.resource_dir = os.path.dirname(sys.executable)
        else:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            self.resource_dir = os.path.dirname(script_dir)

        self.app_version = get_version()

        self.original_body_dir = os.path.join(self.resource_dir, "original_body")
        self.target_body_dir = os.path.join(self.resource_dir, "target_body")
        self.original_outfit_dir = os.path.join(self.resource_dir, "original_outfit")
        default_output_dir = os.path.join(self.resource_dir, "exported_outfit")
        for d in (self.original_body_dir, self.target_body_dir,
                  self.original_outfit_dir, default_output_dir):
            os.makedirs(d, exist_ok=True)

        self.orchestrator = OutfitterOrchestrator()

        self.languages = scan_available_languages(self.resource_dir)

        self.config = ConfigManager(self.resource_dir)
        self.lang_cfg = LanguageConfig(self.resource_dir, config_manager=self.config)
        self.current_lang = self.lang_cfg.load_current_lang(self.languages)
        self.T = TranslationProxy(self.languages, self.current_lang)

        self.original_body_path = self.config.load_original_body_path()
        self.target_body_path = self.config.load_target_body_path()
        self.output_dir = default_output_dir

        # Character Manager
        self.character_manager = CharacterManager(self.resource_dir, self.config)
        self.character_manager.ensure_default_character()
        self.active_char_id = self.character_manager.get_active_char_id()

        self.setStyleSheet(STYLE_SHEET)

        # 显式设置窗口图标，防止任务栏图标在 LoadingOverlay 切换后变为默认图标
        icon_path = os.path.join(self.resource_dir, "core", "assets", "icon.ico")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(self.resource_dir, "icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        w, h = self.config.load_window_size()
        self.resize(w, h)

        central = QWidget()
        self.setCentralWidget(central)
        self.main_layout = QVBoxLayout(central)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        self.show()
        QCoreApplication.processEvents()

        self._startup_loading = LoadingOverlay(
            self,
            text=self.T["loading_startup_text"]
        )

        try:
            hwnd = int(self._startup_loading.winId())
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
            logger.debug("Failed to set DWM rounded corners for loading: %s", e)

        QCoreApplication.processEvents()

        QTimer.singleShot(100, self._init_ui)

    # ------------ Win11 rounded corners ------------

    def _apply_win11_rounded_corners(self):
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
            logger.debug("Failed to set DWM rounded corners: %s", e)

    # ------------ startup loading ------------

    def _hide_startup_loading(self):
        loading = getattr(self, "_startup_loading", None)
        if not loading:
            return

        self._startup_loading = None

        def do_hide():
            nonlocal loading
            try:
                loading.hide()
            except Exception:
                pass
            try:
                loading.deleteLater()
            except Exception:
                pass
            loading = None

        QTimer.singleShot(100, do_hide)

    # ------------ UI init ------------

    def _init_ui(self):
        try:
            self._init_frameless_window(
                title=self.T["title"],
                version=self.app_version,
                resize_margin=8,
                on_lang_changed=self._on_lang_changed,
                languages=self.languages,
                current_lang=self.current_lang,
            )
            self._build_layout(self.main_layout)

            self._apply_win11_rounded_corners()

            self._apply_language_to_ui()

            self._startup_loading_pending: dict = {
                "target": False,
                "outfit": False,
                "ui_ready": True,
            }

            QTimer.singleShot(100, self._validate_outfit_index_on_startup)
            QTimer.singleShot(300, self._restore_last_activated_target)
            QTimer.singleShot(500, self._restore_last_activated_outfit)
            QTimer.singleShot(800, self._apply_show_original_body_on_startup)
            QTimer.singleShot(900, self._apply_show_pf_outfit_on_startup)
            QTimer.singleShot(1000, self._final_startup_loading_check)
            QTimer.singleShot(4000, self._hide_startup_loading)
        except Exception as e:
            logger.error("Failed to initialize UI", exc_info=e)
            self._hide_startup_loading()

    # ------------ startup: outfit index validation ------------

    def _validate_outfit_index_on_startup(self):
        """
        启动时校验 outfit_index：
        - 使用 resource_dir（项目根目录）作为 root_dir，与 orchestrator 保持一致。
        - 仅清理确实不存在的条目，不因为路径前缀不一致而清空索引。
        """
        try:
            output_dir = getattr(self, "output_dir", None)
            if not output_dir or not os.path.isdir(output_dir):
                return
            root_dir = getattr(self, "resource_dir", None)
            if not root_dir:
                return
            # root_dir 与 orchestrator 中 OutfitIndexManager 的 root_dir 保持一致
            index = OutfitIndexManager(root_dir, output_dir)
            index.load(rebuild_on_failure=True)

            # 仅当索引非空时才进行校验清理，避免对首次运行或空索引做多余操作
            outfits = index.index.get("outfits", {})
            if outfits:
                index.validate_and_clean()
                index.save()
        except Exception as e:
            logger.debug("Failed to validate outfit index on startup: %s", e)

    # ------------ restore last activated Target Body ------------

    def _restore_last_activated_target(self):
        pending = getattr(self, "_startup_loading_pending", None)
        try:
            activated_target = self.config.load_activated_target_body_path()
            if not activated_target:
                return

            if pending is not None:
                pending["target"] = True

            tree = getattr(self, "_target_body_tree", None)
            queue = getattr(self, "queue", None)

            try:
                if queue is not None:
                    queue.set_active_target_body_path(activated_target)
                    queue.start_async_refresh_for_target_change()
            except Exception:
                pass

            QTimer.singleShot(
                150,
                lambda p=activated_target, t=tree: (
                    t.activate_file(p) if t is not None else None
                ),
            )
        except Exception:
            pass

    # ------------ restore last activated Outfit ------------

    def _restore_last_activated_outfit(self):
        pending = getattr(self, "_startup_loading_pending", None)
        try:
            activated_outfit = self.config.load_activated_outfit_path()
            if not activated_outfit:
                return

            if pending is not None:
                pending["outfit"] = True

            queue_tree = getattr(self, "queue", None)
            if queue_tree is None:
                return

            QTimer.singleShot(
                100,
                lambda p=activated_outfit, q=queue_tree: (
                    q.activate_file(p) if q is not None else None
                ),
            )
        except Exception:
            pass

    # ------------ startup loading ------------

    def _final_startup_loading_check(self):
        pending = getattr(self, "_startup_loading_pending", None)
        if not pending:
            return

        if not pending.get("target") and not pending.get("outfit"):
            self._hide_startup_loading()
            return

        viewer = getattr(self, "_mesh_viewer", None)
        loaded = getattr(viewer, "_loaded_meshes", {}) if viewer else {}

        if loaded:
            self._hide_startup_loading()

    def _check_startup_loading_after_activations(self):
        QTimer.singleShot(50, self._final_startup_loading_check)

    # ------------ language switching ------------

    def _on_lang_changed(self, lang_code: str):
        if lang_code not in self.languages:
            return
        loading = LoadingOverlay(
            self,
            text=self.T.get("lang_switch_loading_text", "Switching language, please wait..."),
            small_window=True
        )
        def apply():
            self.current_lang = lang_code
            self.T = TranslationProxy(self.languages, self.current_lang)
            self.lang_cfg.save_current_lang(self.current_lang)
            self._apply_language_to_ui()
            try:
                loading.close()
            except Exception:
                pass
        QTimer.singleShot(120, apply)

    def _apply_language_to_ui(self):
        if hasattr(self, "_title_label") and self._title_label:
            self._title_label.setText(self.T["title"])

        if hasattr(self, "edt_original_body"):
            self.edt_original_body.setPlaceholderText(self.T["label_original_body"])

        if hasattr(self, "lbl_status"):
            self.lbl_status.setText(self.T["status_ready"])

        if hasattr(self, "btn_start"):
            self.btn_start.setText(self.T["btn_start_batch"])
        if hasattr(self, "btn_process_single"):
            self.btn_process_single.setText(self.T["btn_process_single"])
        if hasattr(self, "btn_pf_process_active"):
            self.btn_pf_process_active.setText(self.T["btn_pf_process_active"])
        if hasattr(self, "_btn_wireframe"):
            self._btn_wireframe.setText(self.T["btn_wireframe_toggle"])
        if hasattr(self, "_btn_reset_cam"):
            self._btn_reset_cam.setText(self.T["btn_reset_cam"])

        if hasattr(self, "lbl_fit_threshold"):
            self.lbl_fit_threshold.setText(self.T["label_fit_threshold"])
        if hasattr(self, "lbl_push_offset"):
            self.lbl_push_offset.setText(self.T["label_push_offset"])
        if hasattr(self, "cmb_deform_algo"):
            self.cmb_deform_algo.blockSignals(True)
            self.cmb_deform_algo.setItemText(0, self.T["algo_idw"])
            self.cmb_deform_algo.setItemText(1, self.T["algo_rmls"])
            self.cmb_deform_algo.setItemText(2, self.T["algo_bsw"])
            self.cmb_deform_algo.blockSignals(False)

        if hasattr(self, "chk_skip_completed"):
            self.chk_skip_completed.setText(self.T["chk_skip_completed"])

        if hasattr(self, "_btn_load_character_pack"):
            self._btn_load_character_pack.setText(self.T["btn_load_character_pack"])
        if hasattr(self, "_btn_export_character_pack"):
            self._btn_export_character_pack.setText(self.T["btn_export_character_pack"])

        if hasattr(self, "chk_show_original_body"):
            self.chk_show_original_body.setText(self.T["chk_show_original_body"])

        queue = getattr(self, "queue", None)
        if queue is not None:
            try:
                queue.setHeaderLabel(self.T.get("group_outfit_queue", "Outfit Queue"))
            except Exception:
                pass
            try:
                if hasattr(queue, "update_language"):
                    queue.update_language(self.T)
            except Exception:
                pass

        tree = getattr(self, "_target_body_tree", None)
        if tree is not None:
            try:
                tree.setHeaderLabel(self.T.get("group_target_body", "Target Body"))
            except Exception:
                pass

        try:
            g = getattr(self, "_outfit_queue_group", None)
            if g is not None:
                g.setTitle(self.T["group_outfit_queue"])
        except Exception:
            pass

        try:
            g = getattr(self, "_target_body_group", None)
            if g is not None:
                g.setTitle(self.T["group_target_body"])
        except Exception:
            pass

        try:
            g = getattr(self, "_load_bsp_group", None)
            if g is not None:
                g.setTitle(self.T["group_load_from_bsp"])
        except Exception:
            pass

        try:
            g = getattr(self, "_original_group", None)
            if g is not None:
                g.setTitle(self.T["group_original_body"])
        except Exception:
            pass

        try:
            g = getattr(self, "_params_group", None)
            if g is not None:
                g.setTitle(self.T["group_parameters"])
        except Exception:
            pass
            pass

        try:
            g = getattr(self, "_actions_group", None)
            if g is not None:
                g.setTitle(self.T["group_actions"])
        except Exception:
            pass

        if hasattr(self, "lbl_algo"):
            self.lbl_algo.setText(self.T["label_deform_algo"])

        if hasattr(self, "lbl_max_workers"):
            self.lbl_max_workers.setText(self.T["label_max_workers"])
        if hasattr(self, "_max_workers_hint"):
            self._max_workers_hint.setText(self.T["label_max_workers_tip"])

        if hasattr(self, "cmb_max_workers"):
            self.cmb_max_workers.blockSignals(True)
            try:
                auto_label = self.T.get("max_workers_auto", "Auto")
                self.cmb_max_workers.setItemText(0, auto_label)
            except Exception:
                pass
            finally:
                self.cmb_max_workers.blockSignals(False)

        try:
            lbl = getattr(self, "_algo_hint", None)
            if lbl is not None:
                lbl.setText(self.T["label_deform_algo_tip"])
        except Exception:
            pass

        # Penetration Fix controls
        try:
            g = getattr(self, "_pf_group", None)
            if g is not None:
                if hasattr(g, "_title_label") and g._title_label:
                    g._title_label.setText(self.T["group_penetration_fix"])
                elif hasattr(g, "setTitle"):
                    g.setTitle(self.T["group_penetration_fix"])
        except Exception:
            pass

        if hasattr(self, "lbl_pf_description"):
            self.lbl_pf_description.setText(self.T["desc_pf_description"])
        if hasattr(self, "chk_use_penetration_fix"):
            self.chk_use_penetration_fix.setText(self.T["label_use_penetration_fix"])
        if hasattr(self, "chk_show_pf_outfit"):
            self.chk_show_pf_outfit.setText(self.T["chk_show_pf_outfit"])
        if hasattr(self, "btn_delete_pf"):
            self.btn_delete_pf.setText(self.T["btn_delete_pf"])
            self.btn_delete_pf.setToolTip(self.T["tooltip_delete_pf"])
        if hasattr(self, "lbl_pf_push_offset"):
            self.lbl_pf_push_offset.setText(self.T["label_pf_push_offset"])
        if hasattr(self, "lbl_pf_max_iterations"):
            self.lbl_pf_max_iterations.setText(self.T["label_pf_max_iterations"])
        if hasattr(self, "lbl_pf_smooth_iterations"):
            self.lbl_pf_smooth_iterations.setText(self.T["label_pf_smooth_iterations"])

    # ------------ layout ------------

    def _build_layout(self, main_layout: QVBoxLayout):
        # 根据 active_char_id 更新动态路径，确保面板初始化时使用正确的 {char_id} 子目录
        self.original_body_dir = self.config.get_original_body_dir(self.active_char_id)
        self.target_body_dir = self.config.get_target_body_dir(self.active_char_id)
        self.original_outfit_dir = self.config.get_original_outfit_dir(self.active_char_id)
        self.output_dir = self.config.get_exported_outfit_dir(self.active_char_id)

        # 确保目录存在
        for d in (self.original_body_dir, self.target_body_dir,
                  self.original_outfit_dir, self.output_dir):
            os.makedirs(d, exist_ok=True)

        # Character Tab Bar
        self._char_tab_bar = CharacterTabBar()
        self._char_tab_bar.char_selected.connect(self._on_char_selected)
        self._char_tab_bar.char_add_requested.connect(self._on_add_char)
        self._char_tab_bar.char_delete_requested.connect(self._on_delete_char)
        self._char_tab_bar.char_sort_requested.connect(self._on_sort_chars)
        main_layout.addWidget(self._char_tab_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(4)

        left_panel = self._create_left_panel()
        middle_panel = self._create_middle_panel()
        target_body_panel = self._create_target_body_panel()
        right_panel = self._create_right_panel()

        splitter.addWidget(left_panel)
        splitter.addWidget(middle_panel)
        splitter.addWidget(target_body_panel)
        splitter.addWidget(right_panel)

        for i in range(4):
            splitter.setStretchFactor(i, 1)
        splitter.setSizes([400, 400, 400, 400])

        main_layout.addWidget(splitter, stretch=1)

        # Refresh character tabs
        self._refresh_char_tabs()

    # ------------ character tab handlers ------------

    def _refresh_char_tabs(self):
        """Refresh character tab bar display"""
        try:
            characters = self.character_manager.get_characters_dict()
            # Translate workspace display name
            if ConfigManager.DEFAULT_WORKSPACE_ID in characters:
                ws_name = self.T.get("char_workspace_name", "Workspace")
                characters[ConfigManager.DEFAULT_WORKSPACE_ID]["display_name"] = ws_name
            active = self.character_manager.get_active_char_id()
            if hasattr(self, "_char_tab_bar"):
                self._char_tab_bar.set_characters(characters, active)
        except Exception as e:
            logger.error("Failed to refresh char tabs: %s", e, exc_info=True)

    def _on_char_selected(self, char_id: str):
        """Switch active character and refresh all panels"""
        if char_id == self.active_char_id:
            return
        # Show loading overlay
        loading = LoadingOverlay(self, text=self.T.get("loading_switching_char", "Switching character..."), small_window=True)
        try:
            self.character_manager.set_active_char_id(char_id)
            self.active_char_id = char_id
            self._refresh_char_tabs()
            self._refresh_for_character(char_id)
        finally:
            try:
                loading.close()
            except Exception:
                pass
    
    def _refresh_for_character(self, char_id: str):
        """Refresh all paths and panels for the given character"""
        # Update dynamic paths based on character
        self.original_body_dir = self.config.get_original_body_dir(char_id)
        self.target_body_dir = self.config.get_target_body_dir(char_id)
        self.original_outfit_dir = self.config.get_original_outfit_dir(char_id)
        self.output_dir = self.config.get_exported_outfit_dir(char_id)
        
        # Ensure directories exist
        for d in (self.original_body_dir, self.target_body_dir,
                  self.original_outfit_dir, self.output_dir):
            os.makedirs(d, exist_ok=True)
        
        # Refresh Target Body panel
        if hasattr(self, "_target_body_tree") and self._target_body_tree:
            self._target_body_tree.set_root_dir(self.target_body_dir)
            self._target_body_tree.refresh_files()
        
        # Refresh Outfit Queue panel
        if hasattr(self, "queue") and self.queue:
            self.queue.set_root_dir(self.original_outfit_dir)
            self.queue.set_exported_outfit_dir(self.output_dir)
            self.queue.set_target_body_root_dir(self.target_body_dir)
            self.queue.set_char_id(char_id)
            self.queue.refresh_queue()
        
        # Clear 3D viewer
        viewer = getattr(self, "_mesh_viewer", None)
        if viewer:
            viewer.clear()

    def _on_add_char(self):
        """Add new character (import character pack)"""
        # Show loading overlay during the entire import process
        loading = LoadingOverlay(self, text=self.T.get("loading_adding_char", "Adding character..."), small_window=True)
        self._loading_during_add = loading
        self._on_load_character_pack()

    def _on_delete_char(self, char_id: str):
        """Delete character (workspace cannot be deleted - UI does not show delete button for it)"""
        from core.config_manager import ConfigManager
        from .dialogs import show_warning
        
        # workspace is protected at UI level (no delete button shown)
        # and at backend level (delete_character returns None for workspace)
        char_name = self.character_manager.get_char_name(char_id)
        
        # Translate workspace name for display
        if char_name == "__workspace__":
            char_name = self.T.get("char_workspace_name", "Workspace")

        # Get paths that will be deleted
        paths_to_delete = self.config.get_paths_to_delete(char_id)

        # Build confirm dialog with path list (same style as import confirm dialog)
        confirm_dlg = QDialog(parent=self)
        confirm_dlg.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        confirm_dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        confirm_dlg.setModal(True)
        confirm_dlg.setMinimumWidth(420)
        confirm_dlg.setProperty("isDarkMessageBox", True)

        main_layout = QVBoxLayout(confirm_dlg)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Title bar (orange, same as other dialogs)
        title_bar = QWidget()
        title_bar.setObjectName("customTitleBar")
        title_bar.setFixedHeight(32)
        title_bar.setStyleSheet(CONFIRM_DIALOG_TITLE_BAR_STYLE)

        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(10, 0, 6, 0)
        title_layout.setSpacing(6)

        title_label = QLabel(self.T.get("confirm_delete_char_title", "Delete Character"))
        title_label.setStyleSheet(CONFIRM_DIALOG_TITLE_LABEL_STYLE)
        title_layout.addWidget(title_label)
        title_layout.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(36, 26)
        close_btn.setStyleSheet(CONFIRM_DIALOG_CLOSE_BUTTON_STYLE)
        close_btn.clicked.connect(confirm_dlg.reject)
        title_layout.addWidget(close_btn)

        main_layout.addWidget(title_bar)

        # Content
        content = QWidget()
        content.setStyleSheet(CONFIRM_DIALOG_CONTENT_WIDGET_STYLE)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 14, 16, 12)
        content_layout.setSpacing(8)

        # Character name and warning
        warning_text = self.T.get("confirm_delete_char_warning",
            "确定要删除角色 '{name}' 吗？此操作将删除以下数据：").format(name=char_name)
        char_warning_label = QLabel(warning_text)
        char_warning_label.setWordWrap(True)
        char_warning_label.setStyleSheet(CONFIRM_DIALOG_TEXT_LABEL_STYLE)
        content_layout.addWidget(char_warning_label)

        # Dynamic paths list
        path_list = QListWidget()
        path_list.setStyleSheet(CONFIRM_DIALOG_PATH_LIST_STYLE)
        path_list.setMaximumHeight(150)
        path_list.setMinimumHeight(30)

        if paths_to_delete:
            for p in paths_to_delete:
                item = QListWidgetItem(p)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                path_list.addItem(item)
        else:
            no_data_item = QListWidgetItem(
                self.T.get("confirm_delete_no_data",
                    "该角色没有关联的数据文件。")
            )
            no_data_item.setFlags(no_data_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            path_list.addItem(no_data_item)

        content_layout.addWidget(path_list)

        # Continue warning
        continue_label = QLabel(self.T.get("confirm_delete_irreversible",
            "此操作不可撤销，是否继续？"))
        continue_label.setWordWrap(True)
        continue_label.setStyleSheet(CONFIRM_DIALOG_TEXT_LABEL_STYLE)
        content_layout.addWidget(continue_label)

        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 4, 0, 0)
        btn_layout.setSpacing(8)
        btn_layout.addStretch()

        btn_ok = QPushButton(self.T.get("btn_ok", "OK"))
        btn_ok.setObjectName("btn_confirm_ok")
        btn_ok.setFixedSize(110, 32)
        btn_ok.setStyleSheet(CONFIRM_DIALOG_OK_BUTTON_STYLE)
        btn_ok.clicked.connect(lambda: confirm_dlg.accept())
        btn_layout.addWidget(btn_ok)

        btn_cancel = QPushButton(self.T.get("btn_cancel", "Cancel"))
        btn_cancel.setObjectName("btn_confirm_cancel")
        btn_cancel.setFixedSize(110, 32)
        btn_cancel.setStyleSheet(CONFIRM_DIALOG_CANCEL_BUTTON_STYLE)
        btn_cancel.clicked.connect(confirm_dlg.reject)
        btn_layout.addWidget(btn_cancel)

        content_layout.addLayout(btn_layout)
        main_layout.addWidget(content)

        # Drag support
        drag_pos = None

        def paintEvent(event):
            from PyQt6.QtCore import QRectF
            from PyQt6.QtGui import QPainter, QPainterPath, QColor
            painter = QPainter(confirm_dlg)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(QRectF(confirm_dlg.rect()), 8.0, 8.0)
            painter.fillPath(path, QColor(COLOR_BG_SURFACE))
            painter.end()

        def mousePressEvent(event):
            nonlocal drag_pos
            if event.button() == Qt.MouseButton.LeftButton:
                drag_pos = event.globalPosition().toPoint() - confirm_dlg.frameGeometry().topLeft()
            super(QDialog, confirm_dlg).mousePressEvent(event)

        def mouseMoveEvent(event):
            nonlocal drag_pos
            if drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
                confirm_dlg.move(event.globalPosition().toPoint() - drag_pos)
            super(QDialog, confirm_dlg).mouseMoveEvent(event)

        def mouseReleaseEvent(event):
            nonlocal drag_pos
            drag_pos = None
            super(QDialog, confirm_dlg).mouseReleaseEvent(event)

        confirm_dlg.paintEvent = paintEvent
        confirm_dlg.mousePressEvent = mousePressEvent
        confirm_dlg.mouseMoveEvent = mouseMoveEvent
        confirm_dlg.mouseReleaseEvent = mouseReleaseEvent

        if confirm_dlg.exec() == int(QDialog.DialogCode.Accepted):
            loading = LoadingOverlay(self, text=self.T.get("deleting_character", "Deleting..."), small_window=True)
            try:
                new_active = self.character_manager.delete_character(char_id)
                if new_active is not None:
                    self.active_char_id = new_active
                    self._refresh_char_tabs()
                    # 刷新文件树和3D预览
                    self._refresh_for_character(new_active)
                else:
                    show_warning(self, self.T.get("cannot_delete_last_char", "Cannot delete the last character."), T=self.T)
            except Exception as e:
                logger.error("Failed to delete character: %s", e)
            finally:
                try:
                    loading.close()
                except Exception:
                    pass

    def _on_sort_chars(self):
        """Open character sort dialog"""
        from .components import CharacterSortDialog

        characters = self.character_manager.get_characters_dict()
        if len(characters) < 2:
            return

        dlg = CharacterSortDialog(self.T, characters, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_order = dlg.get_new_order()
            if len(new_order) == len(characters):
                self.character_manager.set_char_order(new_order)
                self._refresh_char_tabs()

    # ------------ left panel: 3D preview ------------

    def _create_left_panel(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        viewer = MeshViewer()
        viewer.setObjectName("mesh_viewer")
        self._mesh_viewer = viewer
        layout.addWidget(viewer, stretch=1)

        bottom_bar = QWidget()
        bottom_bar.setStyleSheet(VIEWER_BOTTOM_BAR_STYLE)
        bottom_layout = QHBoxLayout(bottom_bar)
        bottom_layout.setContentsMargins(8, 0, 8, 8)
        bottom_layout.setSpacing(4)
        bottom_layout.addStretch(1)

        btn_wireframe = WireframeButton(self.T["btn_wireframe_toggle"])
        btn_wireframe.set_wireframe_on(viewer._wireframe_enabled)
        btn_wireframe.clicked.connect(
            lambda: self._toggle_wireframe(viewer, btn_wireframe)
        )
        self._btn_wireframe = btn_wireframe

        btn_reset_cam = SmoothHoverButton(self.T["btn_reset_cam"])
        btn_reset_cam.setObjectName("btn_reset_cam")
        btn_reset_cam.setStyleSheet(BTN_RESET_CAM_STYLE)
        btn_reset_cam.clicked.connect(lambda: viewer.reset_camera())
        self._btn_reset_cam = btn_reset_cam

        bottom_layout.addWidget(btn_wireframe)
        bottom_layout.addWidget(btn_reset_cam)
        layout.addWidget(bottom_bar)

        QTimer.singleShot(100, self._restore_camera_position)
        QTimer.singleShot(200, self._load_target_body_then_restore_camera)

        return container

    def _toggle_wireframe(self, viewer: MeshViewer, btn: WireframeButton):
        current = viewer._wireframe_enabled
        viewer.set_wireframe(not current)
        btn.set_wireframe_on(not current)

    def _save_camera_position(self):
        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        try:
            state = viewer.get_camera_state()
            if state:
                self.config.save_camera_position(state["camera_position"])
                self.config.save_wireframe_enabled(state["wireframe_enabled"])
        except Exception:
            pass

    def _restore_camera_position(self):
        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        try:
            cam = self.config.load_camera_position()
            wf = self.config.load_wireframe_enabled()
            viewer.restore_camera_state({
                "camera_position": cam,
                "wireframe_enabled": wf,
            })
            btn = getattr(self, "_btn_wireframe", None)
            if btn:
                btn.set_wireframe_on(wf)
        except Exception:
            pass

    def _load_target_body_then_restore_camera(self):
        self._load_target_body_into_viewer()
        QTimer.singleShot(50, self._restore_camera_position)

    def _load_target_body_into_viewer(self):
        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        path = getattr(self, "target_body_path", "") or ""
        ext = (path or "").lower().endswith((".obj", ".pac"))
        if not path or not ext:
            return
        try:
            viewer.load_mesh_into_viewer(path, name="target_body")
        except Exception as e:
            logger.warning("Failed to load target body into 3D viewer: %s", e)

    # ------------ 3D activation handlers ------------

    def _is_pf_outfit_mode(self) -> bool:
        """Check if Show Penetration Fix Outfit is currently active."""
        chk_pf = getattr(self, "chk_show_pf_outfit", None)
        return chk_pf is not None and chk_pf.isChecked()

    def _on_target_body_activated(self, file_path: str):
        if not file_path:
            return

        original_path = self._target_body_tree.get_activated_file_path()
        if original_path:
            self.config.save_activated_target_body_path(original_path)

            queue = getattr(self, "queue", None)
            if queue is not None:
                queue.set_active_target_body_path(original_path)
                queue.start_async_refresh_for_target_change()

        # In PF mode, do not modify viewer (PF model is independent of target body)
        if self._is_pf_outfit_mode():
            self._update_process_single_enabled()
            return

        try:
            chk = getattr(self, "chk_show_original_body", None)
            if chk is not None and chk.isChecked():
                QTimer.singleShot(30, self._check_startup_loading_after_activations)
                return
        except Exception:
            pass

        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        viewer.clear_prefix("target_body")
        success = viewer.load_mesh_into_viewer(
            path=file_path,
            name="target_body",
            color="white",
            clear_first=False,
            auto_fit_camera=False,
        )
        if not success:
            logger.warning("Failed to load target body into 3D viewer: %s", file_path)

        if success:
            QTimer.singleShot(30, self._check_startup_loading_after_activations)
            self._update_process_single_enabled()

    def _on_target_body_deactivated(self, file_path: str):
        if not file_path:
            return

        queue = getattr(self, "queue", None)
        current_activated = self._target_body_tree.get_activated_file_path()
        if current_activated:
            if queue is not None:
                queue.set_active_target_body_path(current_activated)
            self.config.save_activated_target_body_path(current_activated)
        else:
            if queue is not None:
                queue.set_active_target_body_path(None)
                queue.start_async_refresh_for_target_change()
            self.config.save_activated_target_body_path("")

        # In PF mode, do not clear target_body from viewer (PF model is independent)
        if self._is_pf_outfit_mode():
            self._update_process_single_enabled()
            return

        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        viewer.clear_prefix("target_body")
        self._update_process_single_enabled()

    def _on_outfit_queue_activated(self, file_path: str):
        if not file_path:
            return
        original_path = self.queue.get_activated_file_path()
        if original_path:
            self.config.save_activated_outfit_path(original_path)

        # Re-enable buttons when valid outfit is active (before viewer check)
        self.btn_pf_process_active.setEnabled(True)
        apply_gray_style(self.btn_pf_process_active, gray=False)
        self._update_process_single_enabled()
        QTimer.singleShot(50, self._update_show_pf_outfit_enabled)

        # In PF mode, refresh viewer with PF model instead of normal outfit
        if self._is_pf_outfit_mode():
            self._refresh_viewer_for_pf_outfit()
            return

        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return

        # 实时重新计算当前 target body 对应的导出路径，
        # 避免使用信号传递的过期 load_path（可能指向旧target的导出文件）
        load_path = original_path
        if original_path:
            exported = self.queue._find_exported_file(original_path)
            if exported and os.path.isfile(exported):
                load_path = exported

        viewer.clear_prefix("outfit")
        success = viewer.load_mesh_into_viewer(
            path=load_path,
            name="outfit",
            color="orange",
            clear_first=False,
            auto_fit_camera=False,
        )
        if not success:
            logger.warning("Failed to load outfit into 3D viewer: %s", load_path)

        if success:
            QTimer.singleShot(30, self._check_startup_loading_after_activations)

    def _on_outfit_queue_deactivated(self, file_path: str):
        # In PF mode, clear PF-related meshes (no active outfit to show)
        if self._is_pf_outfit_mode():
            viewer = getattr(self, "_mesh_viewer", None)
            if viewer:
                viewer.clear_prefix("pf_outfit")
                viewer.clear_prefix("original_body")
        else:
            viewer = getattr(self, "_mesh_viewer", None)
            if viewer:
                viewer.clear_prefix("outfit")
        self.config.save_activated_outfit_path("")
        # Disable buttons when no valid outfit is active (e.g., folder selected)
        self.btn_pf_process_active.setEnabled(False)
        apply_gray_style(self.btn_pf_process_active, gray=True)
        self._update_process_single_enabled()
        # Update Show Penetration Fix Outfit state
        self._update_show_pf_outfit_enabled()

    def _update_process_single_enabled(self):
        """Update btn_process_single enabled state based on outfit and target body."""
        has_outfit = self.queue.get_activated_file_path() is not None
        has_target = self._target_body_tree.get_activated_file_path() is not None
        enabled = has_outfit and has_target
        self.btn_process_single.setEnabled(enabled)
        apply_gray_style(self.btn_process_single, gray=not enabled)

    # ------------ middle panel: Outfit Queue ------------

    def _create_middle_panel(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 10, 12, 16)
        layout.setSpacing(10)

        self._outfit_queue_group = QGroupBox(self.T["group_outfit_queue"])
        self._outfit_queue_group.setObjectName("section_card_group")
        queue_layout = QVBoxLayout(self._outfit_queue_group)
        queue_layout.setContentsMargins(10, 14, 10, 10)
        queue_layout.setSpacing(8)

        self.queue = OutfitQueueTree(
            self.original_outfit_dir,
            exported_outfit_dir=self.output_dir,
            active_target_body_path=self.target_body_path or None,
            target_body_root_dir=self.target_body_dir or None,
            T=self.T,
            max_workers=self.config.load_max_workers(),
            char_id=self.active_char_id,
        )

        self.queue.activated_file_changed.connect(self._on_outfit_queue_activated)
        self.queue.deactivated_file_changed.connect(self._on_outfit_queue_deactivated)
        self.queue.refresh_completed.connect(self._maybe_refresh_active_outfit_preview)

        self._outfit_selected_files: list[str] = []
        self.queue.selected_files_changed.connect(self._on_outfit_selected_files_changed)

        queue_layout.addWidget(self.queue, stretch=1)
        layout.addWidget(self._outfit_queue_group, stretch=1)

        return container

    # ------------ target body panel ------------

    def _create_target_body_panel(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(12, 10, 12, 16)
        layout.setSpacing(10)

        self._target_body_group = QGroupBox(self.T["group_target_body"])
        self._target_body_group.setObjectName("section_card_group")
        target_layout = QVBoxLayout(self._target_body_group)
        target_layout.setContentsMargins(10, 14, 10, 10)
        target_layout.setSpacing(8)

        from .target_body_panel import TargetBodyTree
        tree = TargetBodyTree(self.target_body_dir, T=self.T)
        tree.selected_files_changed.connect(self._on_target_body_files_changed)
        tree.activated_file_changed.connect(self._on_target_body_activated)
        tree.deactivated_file_changed.connect(self._on_target_body_deactivated)
        self._target_body_tree = tree

        target_layout.addWidget(tree, stretch=1)
        layout.addWidget(self._target_body_group, stretch=1)

        return container

    def _on_target_body_files_changed(self, files: list):
        if not files:
            self.target_body_path = ""
            self.config.save_target_body_path("")
        else:
            path = files[0]
            self.target_body_path = path
            self.config.save_target_body_path(path)

        queue = getattr(self, "queue", None)
        if queue is not None:
            selected_targets = self._target_body_tree.get_selected_files()
            queue.set_selected_target_bodies_paths(list(selected_targets))

    # ------------ right panel: Parameters + Actions ------------

    def _create_right_panel(self) -> QWidget:
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 12, 12)
        container_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 10, 12, 16)
        layout.setSpacing(10)

        self._right_scroll = scroll
        self._right_scroll_content = content

        # Load From Body Slider Pro
        self._load_bsp_group = QGroupBox(self.T["group_load_from_bsp"])
        self._load_bsp_group.setObjectName("section_card_group")
        load_bsp_layout = QVBoxLayout(self._load_bsp_group)
        load_bsp_layout.setContentsMargins(10, 14, 10, 10)
        load_bsp_layout.setSpacing(8)

        btn_load_pack = SmoothHoverButton(self.T["btn_load_character_pack"])
        btn_load_pack.setObjectName("btn_base_secondary")
        btn_load_pack.clicked.connect(self._on_load_character_pack)
        self._btn_load_character_pack = btn_load_pack
        load_bsp_layout.addWidget(btn_load_pack)

        layout.addWidget(self._load_bsp_group)

        # Original Body
        self._original_group = QGroupBox(self.T["group_original_body"])
        self._original_group.setObjectName("section_card_group")
        original_layout = QVBoxLayout(self._original_group)
        original_layout.setContentsMargins(10, 14, 10, 10)
        original_layout.setSpacing(8)

        orig_row = QHBoxLayout()
        orig_row.setSpacing(6)
        self.edt_original_body = QLineEdit(self.original_body_path or "")
        self.edt_original_body.setReadOnly(True)
        self.edt_original_body.setStyleSheet(PATH_INPUT_READONLY_STYLE)
        self.edt_original_body.setPlaceholderText(self.T["label_original_body"])
        self.edt_original_body.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.edt_original_body.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_orig = SmoothHoverButton(self.T["btn_browse"])
        btn_orig.setObjectName("btn_base_secondary")
        btn_orig.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_orig.clicked.connect(lambda: self._browse_original_body())
        orig_row.addWidget(self.edt_original_body, stretch=1)
        orig_row.addWidget(btn_orig)
        original_layout.addLayout(orig_row)

        self.chk_show_original_body = QCheckBox(self.T["chk_show_original_body"])
        self.chk_show_original_body.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_show_original_body.setChecked(self.config.load_show_original_body())
        self.chk_show_original_body.stateChanged.connect(self._on_show_original_body_changed)
        original_layout.addWidget(self.chk_show_original_body)

        layout.addWidget(self._original_group)

        # Parameters
        self._params_group = QGroupBox(self.T["group_parameters"])
        self._params_group.setObjectName("section_card_group")
        params_layout = QVBoxLayout(self._params_group)
        params_layout.setContentsMargins(10, 14, 10, 10)
        params_layout.setSpacing(8)

        # Fit threshold
        ft_row = QHBoxLayout()
        ft_row.setSpacing(6)
        self.lbl_fit_threshold = QLabel(self.T["label_fit_threshold"])
        self.lbl_fit_threshold.setMinimumWidth(LABEL_WIDTH_LEFT)
        self.spin_fit_threshold = NoWheelSpinBox()
        self.spin_fit_threshold.setRange(0.001, 2.0)
        self.spin_fit_threshold.setValue(self.config.load_fit_threshold())
        self.spin_fit_threshold.setSingleStep(0.01)
        self.spin_fit_threshold.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.spin_fit_threshold.valueChanged.connect(self._on_fit_threshold_changed)
        btn_reset_fit = SmoothHoverButton(self.T["btn_reset"])
        btn_reset_fit.setObjectName("btn_base_secondary")
        btn_reset_fit.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_reset_fit.clicked.connect(
            lambda: self.spin_fit_threshold.setValue(ConfigManager.DEFAULT_FIT_THRESHOLD))
        ft_row.addWidget(self.lbl_fit_threshold)
        ft_row.addWidget(self.spin_fit_threshold, stretch=1)
        ft_row.addWidget(btn_reset_fit)
        params_layout.addLayout(ft_row)

        # Push offset
        po_row = QHBoxLayout()
        po_row.setSpacing(6)
        self.lbl_push_offset = QLabel(self.T["label_push_offset"])
        self.lbl_push_offset.setMinimumWidth(LABEL_WIDTH_LEFT)
        self.spin_push_offset = NoWheelSpinBox()
        self.spin_push_offset.setRange(0.0, 0.05)
        self.spin_push_offset.setValue(self.config.load_push_offset())
        self.spin_push_offset.setDecimals(4)
        self.spin_push_offset.setSingleStep(0.0001)
        self.spin_push_offset.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.spin_push_offset.valueChanged.connect(self._on_push_offset_changed)
        btn_reset_push = SmoothHoverButton(self.T["btn_reset"])
        btn_reset_push.setObjectName("btn_base_secondary")
        btn_reset_push.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_reset_push.clicked.connect(
            lambda: self.spin_push_offset.setValue(ConfigManager.DEFAULT_PUSH_OFFSET))
        po_row.addWidget(self.lbl_push_offset)
        po_row.addWidget(self.spin_push_offset, stretch=1)
        po_row.addWidget(btn_reset_push)
        params_layout.addLayout(po_row)

        # Deformation Algorithm
        algo_row = QHBoxLayout()
        algo_row.setSpacing(6)
        self.lbl_algo = QLabel(self.T["label_deform_algo"])
        self.lbl_algo.setMinimumWidth(LABEL_WIDTH_LEFT)

        self.cmb_deform_algo = NoWheelComboBox()
        self.cmb_deform_algo.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.cmb_deform_algo.setStyleSheet(DEFORM_ALGO_COMBO_STYLE)

        self.cmb_deform_algo.addItem(self.T.get("algo_idw", "IDW (Basic)"), "idw")
        self.cmb_deform_algo.addItem(self.T.get("algo_rmls", "Rigid MLS (Hard Surface)"), "rmls")
        self.cmb_deform_algo.addItem(self.T.get("algo_bsw", "BSW (High Fidelity)"), "bsw")

        saved_algo = self.config.load_deform_algo()
        index = self.cmb_deform_algo.findData(saved_algo)
        if index >= 0:
            self.cmb_deform_algo.setCurrentIndex(index)

        self.cmb_deform_algo.currentIndexChanged.connect(self._on_deform_algo_changed)

        algo_row.addWidget(self.lbl_algo)
        algo_row.addWidget(self.cmb_deform_algo, stretch=1)
        params_layout.addLayout(algo_row)

        self._algo_hint = QLabel(self.T["label_deform_algo_tip"])
        self._algo_hint.setWordWrap(True)
        self._algo_hint.setStyleSheet(PARAM_HINT_LABEL_STYLE)
        self._algo_hint.setFixedHeight(24)
        params_layout.addWidget(self._algo_hint)

        # Single-preview button
        self.btn_process_single = SmoothHoverButton(self.T["btn_process_single"])
        self.btn_process_single.setObjectName("btn_base_secondary")
        self.btn_process_single.clicked.connect(self._on_process_single)
        params_layout.addWidget(self.btn_process_single)

        layout.addWidget(self._params_group)

        # ---- Penetration Fix Group (independent panel) ----
        self._pf_group = QGroupBox(self.T["group_penetration_fix"])
        self._pf_group.setObjectName("section_card_group")
        pf_group_layout = QVBoxLayout(self._pf_group)
        pf_group_layout.setContentsMargins(10, 14, 10, 10)
        pf_group_layout.setSpacing(8)

        # Description label at the top
        self.lbl_pf_description = QLabel(self.T["desc_pf_description"])
        self.lbl_pf_description.setObjectName("pf_description_label")
        self.lbl_pf_description.setStyleSheet(PF_DESCRIPTION_LABEL_STYLE)
        self.lbl_pf_description.setWordWrap(True)
        pf_group_layout.addWidget(self.lbl_pf_description)

        # Push Offset
        pf_offset_row = QHBoxLayout()
        pf_offset_row.setSpacing(6)
        self.lbl_pf_push_offset = QLabel(self.T["label_pf_push_offset"])
        self.lbl_pf_push_offset.setMinimumWidth(LABEL_WIDTH_LEFT)
        self.spin_pf_push_offset = NoWheelSpinBox()
        self.spin_pf_push_offset.setRange(0.0001, 0.05)
        self.spin_pf_push_offset.setValue(self.config.load_penetration_fix_push_offset())
        self.spin_pf_push_offset.setDecimals(4)
        self.spin_pf_push_offset.setSingleStep(0.0001)
        self.spin_pf_push_offset.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.spin_pf_push_offset.valueChanged.connect(self._on_pf_push_offset_changed)
        btn_reset_pf_offset = SmoothHoverButton(self.T["btn_reset"])
        btn_reset_pf_offset.setObjectName("btn_base_secondary")
        btn_reset_pf_offset.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_reset_pf_offset.clicked.connect(
            lambda: self.spin_pf_push_offset.setValue(ConfigManager.DEFAULT_PENETRATION_FIX_PUSH_OFFSET))
        pf_offset_row.addWidget(self.lbl_pf_push_offset)
        pf_offset_row.addWidget(self.spin_pf_push_offset, stretch=1)
        pf_offset_row.addWidget(btn_reset_pf_offset)
        pf_group_layout.addLayout(pf_offset_row)

        # Max Iterations
        pf_iter_row = QHBoxLayout()
        pf_iter_row.setSpacing(6)
        self.lbl_pf_max_iterations = QLabel(self.T["label_pf_max_iterations"])
        self.lbl_pf_max_iterations.setMinimumWidth(LABEL_WIDTH_LEFT)
        self.edt_pf_max_iterations = IntegerOnlyLineEdit()
        self.edt_pf_max_iterations.setStyleSheet(PARAM_INPUT_STYLE)
        self.edt_pf_max_iterations.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.edt_pf_max_iterations.setText(str(self.config.load_penetration_fix_max_iterations()))
        self.edt_pf_max_iterations.textChanged.connect(self._on_pf_max_iterations_text_changed)
        btn_reset_pf_iter = SmoothHoverButton(self.T["btn_reset"])
        btn_reset_pf_iter.setObjectName("btn_base_secondary")
        btn_reset_pf_iter.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_reset_pf_iter.clicked.connect(
            lambda: self.edt_pf_max_iterations.setText(str(ConfigManager.DEFAULT_PENETRATION_FIX_MAX_ITERATIONS))
        )
        pf_iter_row.addWidget(self.lbl_pf_max_iterations)
        pf_iter_row.addWidget(self.edt_pf_max_iterations, stretch=1)
        pf_iter_row.addWidget(btn_reset_pf_iter)
        pf_group_layout.addLayout(pf_iter_row)

        # Smooth Iterations
        pf_smooth_row = QHBoxLayout()
        pf_smooth_row.setSpacing(6)
        self.lbl_pf_smooth_iterations = QLabel(self.T["label_pf_smooth_iterations"])
        self.lbl_pf_smooth_iterations.setMinimumWidth(LABEL_WIDTH_LEFT)
        self.edt_pf_smooth_iterations = IntegerOnlyLineEdit()
        self.edt_pf_smooth_iterations.setStyleSheet(PARAM_INPUT_STYLE)
        self.edt_pf_smooth_iterations.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.edt_pf_smooth_iterations.setText(str(self.config.load_penetration_fix_smooth_iterations()))
        self.edt_pf_smooth_iterations.textChanged.connect(self._on_pf_smooth_iterations_text_changed)
        btn_reset_pf_smooth = SmoothHoverButton(self.T["btn_reset"])
        btn_reset_pf_smooth.setObjectName("btn_base_secondary")
        btn_reset_pf_smooth.setFixedHeight(BUTTON_HEIGHT_INPUT)
        btn_reset_pf_smooth.clicked.connect(
            lambda: self.edt_pf_smooth_iterations.setText(str(ConfigManager.DEFAULT_PENETRATION_FIX_SMOOTH_ITERATIONS))
        )
        pf_smooth_row.addWidget(self.lbl_pf_smooth_iterations)
        pf_smooth_row.addWidget(self.edt_pf_smooth_iterations, stretch=1)
        pf_smooth_row.addWidget(btn_reset_pf_smooth)
        pf_group_layout.addLayout(pf_smooth_row)

        # Show PF Outfit checkbox
        pf_show_row = QHBoxLayout()
        pf_show_row.setSpacing(6)
        self.chk_show_pf_outfit = QCheckBox(self.T["chk_show_pf_outfit"])
        self.chk_show_pf_outfit.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_show_pf_outfit.stateChanged.connect(self._on_show_pf_outfit_changed)
        pf_show_row.addWidget(self.chk_show_pf_outfit, stretch=1)
        pf_group_layout.addLayout(pf_show_row)

        # Process Single PF button
        btn_pf_single = SmoothHoverButton(self.T["btn_pf_process_active"])
        btn_pf_single.setObjectName("btn_base_secondary")
        btn_pf_single.clicked.connect(self._on_process_single_pf)
        self.btn_pf_process_active = btn_pf_single
        pf_group_layout.addWidget(btn_pf_single)

        # Delete PF button
        pf_delete_row = QHBoxLayout()
        pf_delete_row.setSpacing(6)
        self.btn_delete_pf = SmoothHoverButton(self.T["btn_delete_pf"])
        self.btn_delete_pf.setObjectName("btn_delete_pf")
        self.btn_delete_pf.setStyleSheet(BTN_DELETE_PF_STYLE)
        self.btn_delete_pf.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.btn_delete_pf.setToolTip(self.T["tooltip_delete_pf"])
        self.btn_delete_pf.clicked.connect(self._on_delete_pf_for_checked_outfits)
        pf_delete_row.addWidget(self.btn_delete_pf, stretch=1)
        pf_group_layout.addLayout(pf_delete_row)

        # Enable checkbox
        pf_enable_row = QHBoxLayout()
        pf_enable_row.setSpacing(6)
        self.chk_use_penetration_fix = QCheckBox(self.T["label_use_penetration_fix"])
        self.chk_use_penetration_fix.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_use_penetration_fix.setChecked(self.config.load_use_penetration_fix())
        self.chk_use_penetration_fix.stateChanged.connect(self._on_pf_mode_changed)
        pf_enable_row.addWidget(self.chk_use_penetration_fix, stretch=1)
        pf_group_layout.addLayout(pf_enable_row)

        layout.addWidget(self._pf_group)

        # Actions
        self._actions_group = QGroupBox(self.T["group_actions"])
        self._actions_group.setObjectName("section_card_group")
        actions_layout = QVBoxLayout(self._actions_group)
        actions_layout.setContentsMargins(10, 14, 10, 10)
        actions_layout.setSpacing(8)

        # Parallel Threads
        pw_row = QHBoxLayout()
        pw_row.setSpacing(6)
        self.lbl_max_workers = QLabel(self.T["label_max_workers"])
        self.lbl_max_workers.setMinimumWidth(LABEL_WIDTH_LEFT)

        self.cmb_max_workers = NoWheelComboBox()
        self.cmb_max_workers.setFixedHeight(BUTTON_HEIGHT_INPUT)
        self.cmb_max_workers.setStyleSheet(DEFORM_ALGO_COMBO_STYLE)

        auto_label = self.T.get("max_workers_auto", "Auto")
        self.cmb_max_workers.addItem(auto_label, 0)
        for i in range(1, 9):
            self.cmb_max_workers.addItem(str(i), i)

        saved_workers = self.config.load_max_workers()
        auto_workers = ConfigManager.compute_auto_workers()
        if saved_workers == auto_workers or saved_workers <= 0:
            self.cmb_max_workers.setCurrentIndex(0)
        else:
            w_index = self.cmb_max_workers.findData(saved_workers)
            if w_index >= 0:
                self.cmb_max_workers.setCurrentIndex(w_index)
            else:
                self.cmb_max_workers.setCurrentIndex(0)

        self.cmb_max_workers.currentIndexChanged.connect(self._on_max_workers_changed)

        pw_row.addWidget(self.lbl_max_workers)
        pw_row.addWidget(self.cmb_max_workers, stretch=1)
        actions_layout.addLayout(pw_row)

        self._max_workers_hint = QLabel(self.T["label_max_workers_tip"])
        self._max_workers_hint.setWordWrap(True)
        self._max_workers_hint.setStyleSheet(PARAM_HINT_LABEL_STYLE)
        self._max_workers_hint.setFixedHeight(24)
        actions_layout.addWidget(self._max_workers_hint)

        self.btn_start = SmoothHoverButton(self.T["btn_start_batch"])
        self.btn_start.setObjectName("btn_base_primary_green")
        self.btn_start.clicked.connect(self._on_start)
        actions_layout.addWidget(self.btn_start)

        self.chk_skip_completed = QCheckBox(self.T["chk_skip_completed"])
        self.chk_skip_completed.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.chk_skip_completed.setChecked(self.config.load_skip_completed())
        self.chk_skip_completed.stateChanged.connect(self._on_skip_completed_changed)
        actions_layout.addWidget(self.chk_skip_completed)

        btn_export = SmoothHoverButton(self.T["btn_export_character_pack"])
        btn_export.setObjectName("btn_base_primary")
        btn_export.clicked.connect(self._on_export_character_pack)
        actions_layout.addWidget(btn_export)
        self._btn_export_character_pack = btn_export

        self.lbl_status = QLabel(self.T["status_ready"])
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet(STATUS_LABEL_STYLE)

        layout.addWidget(self._actions_group)

        # 所有组紧凑排列：在末尾添加 stretch，防止布局自动伸展填充空间
        layout.addStretch()

        scroll.setWidget(content)

        # Event filters for repaint fix
        filter_obj = RightPanelRepaintFilter(self)
        scroll.installEventFilter(filter_obj)
        content.installEventFilter(filter_obj)
        viewport = scroll.viewport()
        if viewport:
            viewport.installEventFilter(filter_obj)

        vsb = scroll.verticalScrollBar()
        hsb = scroll.horizontalScrollBar()
        if vsb is not None:
            vsb.valueChanged.connect(self._force_right_panel_repaint)
        if hsb is not None:
            hsb.valueChanged.connect(self._force_right_panel_repaint)

        container_layout.addWidget(scroll)

        return container

    # ------------ right panel: repaint fix ------------

    def _force_right_panel_repaint(self):
        try:
            scroll = self._right_scroll
            content = self._right_scroll_content
            viewport = scroll.viewport()

            content.updateGeometry()
            viewport.update()
            content.update()

            for w in content.findChildren(QWidget):
                w.update()

            for w in content.findChildren(QWidget):
                if w.graphicsEffect() is not None:
                    w.repaint()
        except Exception:
            pass

    # ------------ Character Pack: Load From Body Slider Pro ------------

    @pyqtSlot()
    def _on_load_character_pack(self):
        from .dialogs import show_warning, show_info

        def _close_add_loading():
            """Close the loading overlay created during _on_add_char."""
            loading = getattr(self, "_loading_during_add", None)
            if loading is not None:
                try:
                    loading.close()
                except Exception:
                    pass
                self._loading_during_add = None

        zip_path, _ = QFileDialog.getOpenFileName(
            self,
            self.T["dlg_character_pack_title"],
            self.resource_dir,
            self.T["dlg_character_pack_filter"],
        )
        if not zip_path:
            _close_add_loading()
            return

        try:
            character_ids, _, outfit_char_ids = validate_character_pack(zip_path)
        except CharacterPackError as e:
            show_warning(
                self,
                str(e) or self.T["char_pack_invalid_format"],
                self.T.get("char_pack_import_error_title", "Import Error"),
                T=self.T,
            )
            _close_add_loading()
            return
        except Exception as e:
            show_warning(
                self,
                f"Failed to read Character Pack: {e}",
                self.T.get("char_pack_import_error_title", "Import Error"),
                T=self.T,
            )
            _close_add_loading()
            return

        from .dialogs import CharacterPackLoadDialog

        if len(character_ids) == 1:
            selected_id = character_ids[0]
        else:
            existing_ids = set(self.character_manager.get_available_chars())
            dlg = CharacterPackLoadDialog(
                character_ids, self.T, parent=self,
                existing_ids=existing_ids,
                pack_has_outfit_ids=outfit_char_ids,
            )
            if dlg.exec() == QDialog.DialogCode.Accepted:
                selected_id = dlg.get_selected_id()
            else:
                selected_id = None
            if not selected_id:
                _close_add_loading()
                return

        # Confirm import dialog (orange title bar, consistent with other dialogs)
        confirm_dlg = QDialog(parent=self)
        confirm_dlg.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        confirm_dlg.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        confirm_dlg.setModal(True)
        confirm_dlg.setMinimumWidth(420)
        confirm_dlg.setProperty("isDarkMessageBox", True)

        main_layout = QVBoxLayout(confirm_dlg)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Title bar (orange, same as other dialogs)
        title_bar = QWidget()
        title_bar.setObjectName("customTitleBar")
        title_bar.setFixedHeight(32)
        title_bar.setStyleSheet(CONFIRM_DIALOG_TITLE_BAR_STYLE)

        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(10, 0, 6, 0)
        title_layout.setSpacing(6)

        title_label = QLabel(self.T["char_pack_import_confirm_title"])
        title_label.setStyleSheet(CONFIRM_DIALOG_TITLE_LABEL_STYLE)
        title_layout.addWidget(title_label)
        title_layout.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(36, 26)
        close_btn.setStyleSheet(CONFIRM_DIALOG_CLOSE_BUTTON_STYLE)
        close_btn.clicked.connect(confirm_dlg.reject)
        title_layout.addWidget(close_btn)

        main_layout.addWidget(title_bar)

        # Content
        content = QWidget()
        content.setStyleSheet(CONFIRM_DIALOG_CONTENT_WIDGET_STYLE)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(16, 14, 16, 12)
        content_layout.setSpacing(8)

        # Title for paths section
        clear_title_label = QLabel(self.T.get("char_pack_import_clear_paths_title",
            "导入此角色包将清除以下已有数据："))
        clear_title_label.setWordWrap(False)
        clear_title_label.setStyleSheet(CONFIRM_DIALOG_TEXT_LABEL_STYLE)
        content_layout.addWidget(clear_title_label)

        # Dynamic paths list
        paths_to_clean = get_paths_to_clean(selected_id, self.resource_dir)
        path_list = QListWidget()
        path_list.setStyleSheet(CONFIRM_DIALOG_PATH_LIST_STYLE)
        path_list.setMaximumHeight(150)
        path_list.setMinimumHeight(30)

        if paths_to_clean:
            for p in paths_to_clean:
                item = QListWidgetItem(p)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                path_list.addItem(item)
        else:
            no_conflict_item = QListWidgetItem(
                self.T.get("char_pack_import_no_conflict",
                    "没有检测到冲突的数据，可以安全导入。")
            )
            no_conflict_item.setFlags(no_conflict_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            path_list.addItem(no_conflict_item)

        content_layout.addWidget(path_list)

        # Continue warning
        continue_label = QLabel(self.T.get("char_pack_import_confirm_continue",
            "此操作不可撤销，是否继续？"))
        continue_label.setWordWrap(True)
        continue_label.setStyleSheet(CONFIRM_DIALOG_TEXT_LABEL_STYLE)
        content_layout.addWidget(continue_label)

        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 4, 0, 0)
        btn_layout.setSpacing(8)
        btn_layout.addStretch()

        btn_ok = QPushButton(self.T.get("char_pack_import_confirm_ok", "OK"))
        btn_ok.setObjectName("btn_confirm_ok")
        btn_ok.setFixedSize(110, 32)
        btn_ok.setStyleSheet(CONFIRM_DIALOG_OK_BUTTON_STYLE)
        btn_ok.clicked.connect(lambda: confirm_dlg.accept())
        btn_layout.addWidget(btn_ok)

        btn_cancel = QPushButton(self.T.get("char_pack_import_confirm_cancel", "Cancel"))
        btn_cancel.setObjectName("btn_confirm_cancel")
        btn_cancel.setFixedSize(110, 32)
        btn_cancel.setStyleSheet(CONFIRM_DIALOG_CANCEL_BUTTON_STYLE)
        btn_cancel.clicked.connect(confirm_dlg.reject)
        btn_layout.addWidget(btn_cancel)

        content_layout.addLayout(btn_layout)
        main_layout.addWidget(content)

        # Drag support
        drag_pos = None

        def paintEvent(event):
            from PyQt6.QtCore import QRectF
            from PyQt6.QtGui import QPainter, QPainterPath, QColor
            painter = QPainter(confirm_dlg)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(QRectF(confirm_dlg.rect()), 8.0, 8.0)
            painter.fillPath(path, QColor(COLOR_BG_SURFACE))
            painter.end()

        def mousePressEvent(event):
            nonlocal drag_pos
            if event.button() == Qt.MouseButton.LeftButton:
                drag_pos = event.globalPosition().toPoint() - confirm_dlg.frameGeometry().topLeft()
            super(QDialog, confirm_dlg).mousePressEvent(event)

        def mouseMoveEvent(event):
            nonlocal drag_pos
            if drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
                confirm_dlg.move(event.globalPosition().toPoint() - drag_pos)
            super(QDialog, confirm_dlg).mouseMoveEvent(event)

        def mouseReleaseEvent(event):
            nonlocal drag_pos
            drag_pos = None
            super(QDialog, confirm_dlg).mouseReleaseEvent(event)

        confirm_dlg.paintEvent = paintEvent
        confirm_dlg.mousePressEvent = mousePressEvent
        confirm_dlg.mouseMoveEvent = mouseMoveEvent
        confirm_dlg.mouseReleaseEvent = mouseReleaseEvent

        if confirm_dlg.exec() != int(QDialog.DialogCode.Accepted):
            _close_add_loading()
            return

        # === Dialog flow complete: close add loading, show full-screen import loading ===
        _close_add_loading()

        # Show full-screen loading overlay immediately (non-blocking, async)
        import_loading_text = self.T.get("import_loading_title", "正在导入角色...")
        self._import_loading_overlay = LoadingOverlay(
            self, text=import_loading_text, small_window=False, T=self.T
        )
        self._import_loading_overlay.raise_()
        self._import_loading_overlay.activateWindow()

        # Store context for async callbacks
        self._import_context = {
            "zip_path": zip_path,
            "selected_id": selected_id,
        }

        # Start async import worker
        from core.character_pack_import_worker import CharacterPackImportWorker
        self._import_worker = CharacterPackImportWorker(
            zip_path=zip_path,
            character_id=selected_id,
            resource_dir=self.resource_dir,
        )
        self._import_worker.progress.connect(self._on_import_progress)
        self._import_worker.finished.connect(self._on_import_finished)
        self._import_worker.start()

    # ------------ Import Worker Callbacks ------------

    @pyqtSlot(str)
    def _on_import_progress(self, stage: str):
        """Update loading overlay text based on import stage."""
        overlay = getattr(self, "_import_loading_overlay", None)
        if overlay is None:
            return
        try:
            label = getattr(overlay, "label", None)
            if label is None:
                return
            text_map = {
                "cleaning_existing_data": self.T.get("import_cleaning_data", "正在清理已有数据..."),
                "extracting_character_pack": self.T.get("import_extracting_pack", "正在解压角色包..."),
                "import_complete": self.T.get("import_refreshing_ui", "正在刷新界面..."),
            }
            text = text_map.get(stage, self.T.get("import_loading_title", "正在导入角色..."))
            label.setText(text)
        except Exception:
            pass

    @pyqtSlot(bool, str, str)
    def _on_import_finished(self, success: bool, original_pac_path: str, error: str):
        """Handle import worker completion."""
        from .dialogs import show_error, show_info

        # Close import loading overlay
        overlay = getattr(self, "_import_loading_overlay", None)
        if overlay is not None:
            try:
                overlay.close()
            except Exception:
                pass
            self._import_loading_overlay = None

        # Clean up worker
        worker = getattr(self, "_import_worker", None)
        if worker is not None:
            try:
                worker.wait()
            except Exception:
                pass
            self._import_worker = None

        ctx = getattr(self, "_import_context", {})
        selected_id = ctx.get("selected_id", "")

        if not success:
            from .dialogs import show_error
            show_error(
                self,
                error or self.T.get("char_pack_import_error_title", "Import Error"),
                T=self.T,
                root_dir=self.resource_dir,
                prefix="import_error",
            )
            return

        # Sync Original Body
        if original_pac_path:
            self.original_body_path = original_pac_path
            self.config.save_original_body_path(original_pac_path)
            if hasattr(self, "edt_original_body"):
                self.edt_original_body.setText(original_pac_path)

        # Success message
        msg = self.T["char_pack_import_success_msg"].format(cid=selected_id)
        show_info(
            self,
            msg,
            self.T.get("char_pack_import_success_title", "Import Complete"),
            T=self.T,
        )

        # Refresh Target Body tree
        tree = getattr(self, "_target_body_tree", None)
        if tree is not None:
            try:
                tree.refresh()
            except Exception:
                pass

        # Refresh character tabs
        self._refresh_char_tabs()

        # Auto-switch to the imported character
        self.character_manager.set_active_char_id(selected_id)
        self.active_char_id = selected_id
        self._refresh_char_tabs()
        self._refresh_for_character(selected_id)

    # ------------ Export Character & Outfits Pack (QThread worker) ------------

    @pyqtSlot()
    def _on_export_character_pack(self):
        from .dialogs import show_warning, show_info

        # 直接导出当前选中的角色
        selected_id = self.active_char_id

        # 验证当前角色的配置文件是否存在
        char_config_dir = os.path.join(self.resource_dir, "char_config")
        char_config_file = os.path.join(char_config_dir, f"{selected_id}.json")
        if not os.path.isfile(char_config_file):
            show_warning(
                self,
                self.T["export_no_character_config_msg"],
                self.T["export_no_character_config_title"],
                T=self.T,
            )
            return

        # 弹出系统保存对话框，让用户选择保存路径和文件名
        default_filename = f"Character_and_Outfits_{selected_id}.zip"
        output_zip_path, _ = QFileDialog.getSaveFileName(
            self,
            self.T.get("export_save_pack_title", "Save Character Pack"),
            default_filename,
            self.T.get("export_zip_filter", "ZIP Files (*.zip)"),
        )
        # 如果用户取消选择，则不继续
        if not output_zip_path:
            return

        self._btn_export_character_pack.setEnabled(False)

        # Determine max_workers
        max_workers = self.config.load_max_workers()
        if max_workers is None or max_workers <= 0:
            max_workers = 0

        # Progress dialog (non-modal)
        self._export_progress_dlg = BatchProgressDialog(self, T=self.T)
        dlg = self._export_progress_dlg
        dlg.setModal(False)
        dlg.setWindowTitle(dlg.T.get("export_packing_title", "Packing Progress"))
        dlg.info_label.setText(
            dlg.T.get("export_stage_converting", "Converting OBJ to PAC...")
        )
        dlg.count_label.hide()
        dlg.progress_bar.setValue(0)
        dlg.set_busy(True)

        # Cancellation flag
        self._export_cancel_flag = {"cancelled": False}
        self._export_thread: Optional[QThread] = None
        self._export_worker = None

        def on_export_cancel_requested():
            if not self._export_cancel_flag["cancelled"]:
                self._export_cancel_flag["cancelled"] = True
                # Clean up any leftover outfitter_pack_* temp directories on cancel
                try:
                    import tempfile
                    import glob
                    import time
                    tmp_root = tempfile.gettempdir()
                    now = time.time()
                    for d in glob.glob(os.path.join(tmp_root, "outfitter_pack_*")):
                        if not os.path.isdir(d):
                            continue
                        try:
                            mtime = os.path.getmtime(d)
                        except Exception:
                            mtime = 0
                        # Aggressively clean on cancel: remove if older than 5 seconds,
                        # so even quick re-run won't see stale leftovers.
                        if now - mtime > 5:
                            shutil.rmtree(d, ignore_errors=True)
                except Exception:
                    pass

                try:
                    dlg.close()
                except Exception:
                    pass

                # Restore button immediately on cancel
                self._btn_export_character_pack.setEnabled(True)
                self.lbl_status.setText(
                    self.T.get("status_cancelled", "Batch processing cancelled.")
                )

        dlg.cancel_requested.connect(on_export_cancel_requested)

        # Update progress UI
        def on_export_progress(current: int, stage: str = ""):
            if self._export_cancel_flag.get("cancelled"):
                return
            if not dlg.isVisible():
                return
            try:
                dlg.progress_bar.setValue(current)

                # Choose stage label
                if stage == "converting":
                    stage_text = dlg.T.get(
                        "export_stage_converting", "Converting OBJ to PAC..."
                    )
                elif stage == "compressing":
                    stage_text = dlg.T.get(
                        "export_stage_compressing", "Compressing..."
                    )
                elif stage == "finalizing":
                    stage_text = dlg.T.get(
                        "export_stage_finalizing", "Finalizing pack..."
                    )
                else:
                    stage_text = dlg.T.get(
                        "export_packing_status", "Packing..."
                    ).format(pct=current)

                dlg.info_label.setText(stage_text)
            except Exception:
                pass

        # On success
        def on_finished_ok(zip_path: str):
            def apply_completion():
                try:
                    dlg.set_busy(False)
                    dlg.progress_bar.setValue(100)
                    dlg.info_label.setText(
                        dlg.T.get(
                            "export_complete_status",
                            "Packing complete. You may now close this dialog."
                        )
                    )
                except Exception:
                    pass

                def on_ok():
                    self._btn_export_character_pack.setEnabled(True)

                def on_open_folder():
                    if not zip_path:
                        return
                    folder = os.path.dirname(os.path.abspath(zip_path))
                    if sys.platform == "win32":
                        try:
                            subprocess.Popen(["explorer", folder])
                        except Exception:
                            pass
                    else:
                        try:
                            subprocess.Popen(
                                ["xdg-open", folder],
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                            )
                        except Exception:
                            pass

                # Connect to the OK button's clicked signal directly
                dlg.ok_button.clicked.connect(on_ok)
                dlg.open_folder_requested.connect(on_open_folder)

            QTimer.singleShot(200, apply_completion)

        # On error
        def on_finished_error(msg: str):
            try:
                dlg.close()
            except Exception:
                pass
            from .dialogs import show_error
            show_error(
                self,
                msg,
                T=self.T,
                root_dir=self.resource_dir,
                prefix="export_error",
            )
            self._btn_export_character_pack.setEnabled(True)
            self.lbl_status.setText(self.T["status_failed"])

        # Show dialog
        dlg.show()

        # Start export in a background QThread
        from core.export_pack_worker import ExportPackWorker

        self._export_worker = ExportPackWorker(
            character_id=selected_id,
            resource_dir=self.resource_dir,
            max_workers=max_workers,
            output_zip_path=output_zip_path,
        )

        self._export_thread = QThread()
        self._export_worker.moveToThread(self._export_thread)

        self._export_thread.started.connect(self._export_worker.run)
        self._export_worker.progress.connect(on_export_progress)
        self._export_worker.finished_ok.connect(on_finished_ok)
        self._export_worker.finished_error.connect(on_finished_error)

        # Clean up thread when done
        def on_thread_finished():
            thread = self._export_thread
            self._export_thread = None
            QTimer.singleShot(500, thread.deleteLater)

        self._export_thread.finished.connect(on_thread_finished)

        self._export_thread.start()

    # ------------ helper: clear directory ------------

    def _clear_directory(self, dir_path: str):
        if not os.path.isdir(dir_path):
            return
        for entry in os.listdir(dir_path):
            full = os.path.join(dir_path, entry)
            if os.path.isdir(full):
                shutil.rmtree(full, ignore_errors=True)
            else:
                try:
                    os.remove(full)
                except Exception:
                    pass

    # ------------ queue helpers ------------

    def _on_outfit_selected_files_changed(self, files: list):
        self._outfit_selected_files = files

    # ------------ parameters change handlers ------------

    def _on_fit_threshold_changed(self, value: float):
        self.config.save_fit_threshold(value)

    def _on_push_offset_changed(self, value: float):
        self.config.save_push_offset(value)

    def _on_deform_algo_changed(self, index):
        algo_key = self.cmb_deform_algo.currentData()
        self.config.save_deform_algo(algo_key)

    def _on_max_workers_changed(self, index):
        value = self.cmb_max_workers.currentData()
        if value is None:
            return
        if value == 0:
            self.config.save_max_workers(0)
        else:
            self.config.save_max_workers(int(value))

    def _on_skip_completed_changed(self, state):
        self.config.save_skip_completed(state != 0)

    # ------------ Penetration Fix handlers ------------

    def _on_pf_mode_changed(self, state):
        use_pf = (state != 0)
        self.config.save_use_penetration_fix(use_pf)

    def _on_pf_push_offset_changed(self, value: float):
        self.config.save_penetration_fix_push_offset(value)

    def _on_pf_max_iterations_text_changed(self, text: str):
        try:
            v = int(text)
            if v > 0:
                self.config.save_penetration_fix_max_iterations(v)
        except (ValueError, TypeError):
            pass

    def _on_pf_smooth_iterations_text_changed(self, text: str):
        try:
            v = int(text)
            if v >= 0:
                self.config.save_penetration_fix_smooth_iterations(v)
        except (ValueError, TypeError):
            pass

    # ------------ Delete Penetration Fix handler ------------

    def _on_delete_pf_for_checked_outfits(self):
        """Delete Penetration Fix files for checked (checkbox-selected) outfit items."""
        from typing import Set

        # 1. Collect checked outfit original paths
        checked_outfit_paths: Set[str] = set()
        tree = self.queue._tree
        for i in range(tree.topLevelItemCount()):
            self.queue._collect_checked_original_paths(tree.topLevelItem(i), checked_outfit_paths)

        if not checked_outfit_paths:
            from .dialogs import DarkMessageBox
            dlg = DarkMessageBox(
                self,
                title=self.T["delete_pf_no_selection_title"],
                text=self.T["delete_pf_no_selection_msg"],
                icon=QMessageBox.Icon.Warning,
            )
            dlg.exec()
            return

        # 2. Confirmation dialog
        count = len(checked_outfit_paths)
        msg = self.T["delete_pf_confirm_msg"].format(count=count)
        from .dialogs import DarkMessageBox
        dlg = DarkMessageBox(
            self,
            title=self.T["delete_pf_confirm_title"],
            text=msg,
            icon=QMessageBox.Icon.Question,
        )
        if dlg.exec() != 1:  # Not OK
            return

        # 3. Delete PF files and config entries
        self.lbl_status.setText(self.T["status_pf_deleting"])
        deleted = 0
        for outfit_path in checked_outfit_paths:
            # Delete PF model file
            pf_path = build_penetration_fix_output_path(
                self.output_dir, self.original_outfit_dir, outfit_path
            )
            if os.path.isfile(pf_path):
                try:
                    os.remove(pf_path)
                    deleted += 1
                except Exception as e:
                    logger.warning("Failed to delete PF file %s: %s", pf_path, e)

            # Delete PF config entry from outfit_config/{char_id}.json
            try:
                from core.outfit_config_manager import OutfitConfigManager
                config_mgr = OutfitConfigManager(self.resource_dir)
                outfit_mod_path = os.path.relpath(outfit_path, self.original_outfit_dir)
                config_mgr.delete_outfit_slider(self.active_char_id, outfit_mod_path, "penetration_fix")
            except Exception as e:
                logger.warning("Failed to delete PF config for %s: %s", outfit_path, e)

        # 4. Clean up empty directories under custom/penetration_fix/
        self._clean_empty_pf_dirs()

        # 5. Full refresh to update PF badges
        self.queue.refresh()

        # 6. Refresh Show Penetration Fix Outfit state
        self._update_show_pf_outfit_enabled()

        self.lbl_status.setText(self.T["status_pf_deleted"])

    def _clean_empty_pf_dirs(self):
        """Remove empty directories under custom/penetration_fix/ after deletion.
        Also remove the penetration_fix base directory itself if it becomes empty."""
        pf_base = os.path.join(self.output_dir, "custom", "penetration_fix")
        if not os.path.isdir(pf_base):
            return
        for dirpath, dirnames, filenames in os.walk(pf_base, topdown=False):
            try:
                if not os.listdir(dirpath):
                    os.rmdir(dirpath)
            except OSError:
                pass

    # ------------ show_original_body ------------

    @pyqtSlot(int)
    def _on_show_original_body_changed(self, state):
        show_original = (state != 0)
        self.config.save_show_original_body(show_original)
        self._refresh_viewer_for_show_original_body()

    def _refresh_viewer_for_show_original_body(self):
        # 如果 PF 已勾选，由 PF 逻辑接管 viewer 刷新
        chk_pf = getattr(self, "chk_show_pf_outfit", None)
        if chk_pf is not None and chk_pf.isChecked():
            self._refresh_viewer_for_pf_outfit()
            return
        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        try:
            chk = getattr(self, "chk_show_original_body", None)
            if chk is None:
                return
            show_original = chk.isChecked()
        except Exception:
            return

        original_path = getattr(self, "original_body_path", "") or ""
        valid_original = original_path and original_path.lower().endswith((".obj", ".pac"))

        activated_target = ""
        try:
            activated_target = self.config.load_activated_target_body_path() or ""
        except Exception:
            activated_target = ""
        valid_target = activated_target and activated_target.lower().endswith((".obj", ".pac"))

        if show_original:
            viewer.clear_prefix("target_body")
            if valid_original:
                viewer.load_mesh_into_viewer(
                    path=original_path,
                    name="original_body",
                    color="beige",
                    clear_first=True,
                    auto_fit_camera=False,
                )
            else:
                viewer.clear_prefix("original_body")
        else:
            viewer.clear_prefix("original_body")
            if valid_target:
                viewer.load_mesh_into_viewer(
                    path=activated_target,
                    name="target_body",
                    color="white",
                    clear_first=True,
                    auto_fit_camera=False,
                )
            else:
                viewer.clear_prefix("target_body")

    # ------------ startup: apply show_original_body state ------------

    def _apply_show_original_body_on_startup(self):
        try:
            chk = getattr(self, "chk_show_original_body", None)
            if chk is None:
                return
            show_original = self.config.load_show_original_body()
            if chk.isChecked() != show_original:
                chk.setChecked(show_original)
            self._refresh_viewer_for_show_original_body()
        except Exception:
            pass

    # ------------ show_pf_outfit ------------

    def _has_pf_model_for_active_outfit(self) -> bool:
        """Check if the currently active outfit has a PF model."""
        active_outfit = self.queue.get_activated_file_path()
        if not active_outfit:
            return False
        try:
            from core.outfit_config_manager import OutfitConfigManager
            config_mgr = OutfitConfigManager(self.resource_dir)
            outfit_mod_path = os.path.relpath(active_outfit, self.original_outfit_dir)
            slider = config_mgr.get_outfit_slider(
                self.active_char_id, outfit_mod_path, "penetration_fix"
            )
            return slider is not None
        except Exception:
            return False

    def _update_show_pf_outfit_enabled(self):
        """Update checkbox enabled/gray state based on whether PF model exists."""
        chk = getattr(self, "chk_show_pf_outfit", None)
        if chk is None:
            return
        has_pf = self._has_pf_model_for_active_outfit()
        chk.setEnabled(has_pf)
        apply_gray_style(chk, gray=not has_pf)
        if not has_pf and chk.isChecked():
            chk.blockSignals(True)
            chk.setChecked(False)
            chk.blockSignals(False)
            self.config.save_show_pf_outfit(False)
            self._refresh_viewer_for_normal_mode()

    @pyqtSlot(int)
    def _on_show_pf_outfit_changed(self, state):
        show_pf = (state != 0)
        self.config.save_show_pf_outfit(show_pf)
        # 联动 Show Original Body
        chk_orig = getattr(self, "chk_show_original_body", None)
        if chk_orig is not None:
            chk_orig.blockSignals(True)
            chk_orig.setChecked(show_pf)
            chk_orig.blockSignals(False)
            self.config.save_show_original_body(show_pf)
        self._refresh_viewer_for_pf_outfit()

    def _refresh_viewer_for_pf_outfit(self):
        viewer = getattr(self, "_mesh_viewer", None)
        if viewer is None:
            return
        chk = getattr(self, "chk_show_pf_outfit", None)
        if chk is None:
            return
        if not chk.isChecked():
            self._refresh_viewer_for_normal_mode()
            return
        active_outfit = self.queue.get_activated_file_path()
        # 清除所有旧模型
        viewer.clear_prefix("outfit")
        viewer.clear_prefix("target_body")
        viewer.clear_prefix("original_body")
        viewer.clear_prefix("pf_outfit")
        # 根据 Show Original Body 状态加载 Body
        show_original = False
        chk_orig = getattr(self, "chk_show_original_body", None)
        if chk_orig is not None:
            show_original = chk_orig.isChecked()
        if show_original:
            original_path = getattr(self, "original_body_path", "") or ""
            if original_path and original_path.lower().endswith((".obj", ".pac")):
                viewer.load_mesh_into_viewer(
                    path=original_path,
                    name="original_body",
                    color="beige",
                    clear_first=False,
                    auto_fit_camera=False,
                )
        if not active_outfit:
            return
        pf_path = build_penetration_fix_output_path(
            self.output_dir, self.original_outfit_dir, active_outfit
        )
        if not os.path.isfile(pf_path):
            return
        viewer.load_mesh_into_viewer(
            path=pf_path,
            name="pf_outfit",
            color="green",
            clear_first=False,
            auto_fit_camera=False,
        )

    def _refresh_viewer_for_normal_mode(self):
        """Restore normal preview: Target Body + Outfit."""
        viewer = getattr(self, "_mesh_viewer", None)
        if viewer is None:
            return
        viewer.clear_prefix("pf_outfit")
        viewer.clear_prefix("original_body")
        activated_target = self._target_body_tree.get_activated_file_path()
        if activated_target:
            viewer.clear_prefix("target_body")
            viewer.load_mesh_into_viewer(
                path=activated_target,
                name="target_body",
                color="white",
                clear_first=False,
                auto_fit_camera=False,
            )
        active_outfit = self.queue.get_activated_file_path()
        if active_outfit:
            load_path = active_outfit
            exported = self.queue._find_exported_file(active_outfit)
            if exported and os.path.isfile(exported):
                load_path = exported
            viewer.clear_prefix("outfit")
            viewer.load_mesh_into_viewer(
                path=load_path,
                name="outfit",
                color="orange",
                clear_first=False,
                auto_fit_camera=False,
            )

    def _apply_show_pf_outfit_on_startup(self):
        try:
            chk = getattr(self, "chk_show_pf_outfit", None)
            if chk is None:
                return
            self._update_show_pf_outfit_enabled()
            if chk.isEnabled() and self.config.load_show_pf_outfit():
                chk.blockSignals(True)
                chk.setChecked(True)
                chk.blockSignals(False)
                # 联动 Show Original Body
                chk_orig = getattr(self, "chk_show_original_body", None)
                if chk_orig is not None:
                    chk_orig.blockSignals(True)
                    chk_orig.setChecked(True)
                    chk_orig.blockSignals(False)
                    self.config.save_show_original_body(True)
                self._refresh_viewer_for_pf_outfit()
        except Exception:
            pass

    # ------------ file selection helpers ------------

    def _browse_original_body(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.T["dlg_select_file_title"],
            self.original_body_dir,
            self.T["filter_mesh"]
        )
        if not path:
            return
        self._set_original_body(path)

    def _browse_file(self, setter):
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.T["dlg_select_file_title"],
            self.resource_dir,
            self.T["filter_mesh"]
        )
        if path:
            setter(path)

    def _set_original_body(self, path: str):
        path = os.path.abspath(path)
        base_dir = os.path.normpath(self.original_body_dir)
        if not path.startswith(base_dir + os.sep):
            dest_name = os.path.basename(path)
            dest_path = os.path.join(base_dir, dest_name)
            try:
                shutil.copy2(path, dest_path)
                path = dest_path
            except Exception as e:
                logger.warning("Failed to copy original body to original_body: %s", e)

        self.original_body_path = path
        self.config.save_original_body_path(path)
        if hasattr(self, "edt_original_body"):
            self.edt_original_body.setText(path)

    def _set_target_body(self, path: str):
        path = os.path.abspath(path)
        if not path.startswith(os.path.normpath(self.target_body_dir) + os.sep):
            dest_name = os.path.basename(path)
            dest_path = os.path.join(self.target_body_dir, dest_name)
            try:
                shutil.copy2(path, dest_path)
                path = dest_path
            except Exception as e:
                logger.warning("Failed to copy target body to target_body: %s", e)

        self.target_body_path = path
        self.config.save_target_body_path(path)

    # ------------ single-preview action ------------

    @pyqtSlot()
    def _on_process_single(self):
        from .dialogs import show_warning
        if not self.original_body_path:
            show_warning(self, self.T["status_must_set_original_body"], T=self.T)
            return

        active_outfit = self.queue.get_activated_file_path()
        if not active_outfit:
            show_warning(self, self.T["status_single_no_outfit_active"], T=self.T)
            return

        selected_items = self.queue._tree.selectedItems()
        if len(selected_items) > 1:
            show_warning(self, self.T["status_single_multi_outfit_active"], T=self.T)
            return

        active_target = self._target_body_tree.get_activated_file_path()
        if not active_target:
            show_warning(self, self.T["status_single_no_target_active"], T=self.T)
            return

        target_selected_items = self._target_body_tree._tree.selectedItems()
        if len(target_selected_items) > 1:
            show_warning(self, self.T["status_target_body_multiple"], T=self.T)
            return

        self.btn_process_single.setEnabled(False)
        self.lbl_status.setText(self.T["status_starting"])

        fit_threshold = float(self.spin_fit_threshold.value())
        push_offset = float(self.spin_push_offset.value())

        QTimer.singleShot(
            50,
            lambda: self._run_single_process(
                outfit_path=active_outfit,
                target_body_path=active_target,
                fit_threshold=fit_threshold,
                push_offset=push_offset,
            ),
        )

    # ------------ single Penetration Fix action ------------

    @pyqtSlot()
    def _on_process_single_pf(self):
        """Entry point for Penetration Fix on the active outfit item."""
        from .dialogs import show_warning
        if not self.original_body_path:
            show_warning(self, self.T["status_must_set_original_body"], T=self.T)
            return

        active_outfit = self.queue.get_activated_file_path()
        if not active_outfit:
            show_warning(self, self.T["status_single_no_outfit_active"], T=self.T)
            return

        selected_items = self.queue._tree.selectedItems()
        if len(selected_items) > 1:
            show_warning(self, self.T["status_single_multi_outfit_active"], T=self.T)
            return

        self.btn_pf_process_active.setEnabled(False)
        self.lbl_status.setText(self.T["status_starting"])

        QTimer.singleShot(
            50,
            lambda: self._run_single_pf(outfit_path=active_outfit),
        )

    @pyqtSlot()
    def _run_single_pf(self, outfit_path):
        """Run Penetration Fix for a single outfit without Target Body."""
        from core.orchestrator import start_penetration_fix_for_outfits

        self._loading = LoadingOverlay(
            self,
            text=self.T["processing_outfits_text"],
            small_window=True,
            T=self.T
        )

        pf_push_offset = float(self.spin_pf_push_offset.value())
        pf_max_iterations = self.edt_pf_max_iterations.get_value(
            default=ConfigManager.DEFAULT_PENETRATION_FIX_MAX_ITERATIONS
        )
        pf_smooth_iterations = self.edt_pf_smooth_iterations.get_value(
            default=ConfigManager.DEFAULT_PENETRATION_FIX_SMOOTH_ITERATIONS
        )
        max_workers = self.config.load_max_workers()
        char_id = self.active_char_id

        class PFWorker(QObject):
            progress = pyqtSignal(int, int, str)
            finished_ok = pyqtSignal(bool)

            def __init__(self, mw, outfit):
                super().__init__()
                self.mw = mw
                self.outfit_path = outfit

            def run(self):
                try:
                    def progress(current, total, name):
                        self.progress.emit(current, total, name)

                    ok = start_penetration_fix_for_outfits(
                        original_body_path=self.mw.original_body_path,
                        outfit_file_paths=[self.outfit_path],
                        outfit_root_dir=self.mw.original_outfit_dir,
                        output_directory=self.mw.output_dir,
                        char_id=char_id,
                        root_dir=self.mw.resource_dir,
                        push_offset=pf_push_offset,
                        max_iterations=pf_max_iterations,
                        smooth_iterations=pf_smooth_iterations,
                        max_workers=max_workers,
                        progress_callback=progress,
                    )
                    self.finished_ok.emit(ok)
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).error(
                        "PF single error: %s", e, exc_info=True
                    )
                    self.finished_ok.emit(False)

        thread = QThread()
        worker = PFWorker(self, outfit_path)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)

        def on_prog(current, total, name):
            if self._loading and hasattr(self._loading, "label"):
                self._loading.label.setText(
                    self.T["processing_item"].format(
                        current=current + 1, total=total, name=name
                    )
                )

        worker.progress.connect(on_prog)

        def on_finished(ok):
            self._hide_loading()
            self.btn_pf_process_active.setEnabled(True)
            if ok:
                self.lbl_status.setText(self.T["status_pf_completed"])
                self.queue.start_async_refresh_for_target_change()
                self._maybe_refresh_active_outfit_preview()
                # Refresh Show Penetration Fix Outfit state after PF processing
                self._update_show_pf_outfit_enabled()
            else:
                self.lbl_status.setText(self.T["status_failed"])

            def cleanup():
                try:
                    thread.quit()
                except Exception:
                    pass
                try:
                    thread.wait()
                except Exception:
                    pass
                try:
                    worker.deleteLater()
                except Exception:
                    pass
                try:
                    thread.deleteLater()
                except Exception:
                    pass
            QTimer.singleShot(200, cleanup)

        worker.finished_ok.connect(on_finished)
        thread.start()

    @pyqtSlot()
    def _run_single_process(self, outfit_path, target_body_path, fit_threshold, push_offset):
        # Use a background thread so the UI stays responsive
        self._loading = LoadingOverlay(
            self,
            text=self.T["processing_outfits_text"],
            small_window=True,
            T=self.T
        )

        deform_algo = self.cmb_deform_algo.currentData() or "bsw"

        class SingleWorker(QObject):
            progress = pyqtSignal(int, int, str)
            finished_ok = pyqtSignal(bool, list)  # ok, skipped-outfit failures

            def __init__(self, mw, outfit, target, ft, po):
                super().__init__()
                self.mw = mw
                self.outfit_path = outfit
                self.target_body_path = target
                self.fit_threshold = ft
                self.push_offset = po

            def run(self):
                def progress(current: int, total: int, name: str):
                    self.progress.emit(current, total, name)

                failures = []
                ok = self.mw.orchestrator.start_batch_process_for_target(
                    original_body_path=self.mw.original_body_path,
                    target_body_path=self.target_body_path,
                    outfit_file_paths=[self.outfit_path],
                    outfit_root_dir=self.mw.original_outfit_dir,
                    output_directory=self.mw.output_dir,
                    target_body_root_dir=self.mw.target_body_dir,
                    fit_threshold=self.fit_threshold,
                    push_offset=self.push_offset,
                    deform_algo=deform_algo,
                    progress_callback=progress,
                    root_dir=self.mw.resource_dir,
                    failures=failures,
                )
                self.finished_ok.emit(ok, failures)

        thread = QThread()
        worker = SingleWorker(self, outfit_path, target_body_path, fit_threshold, push_offset)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)

        def on_prog(current: int, total: int, name: str):
            if self._loading and hasattr(self._loading, "label"):
                self._loading.label.setText(
                    self.T["processing_item"].format(
                        current=current + 1,
                        total=total,
                        name=name
                    )
                )

        worker.progress.connect(on_prog)

        def on_finished(ok: bool, failures: list = None):
            failures = failures or []
            self._hide_loading()
            self.btn_process_single.setEnabled(True)
            if ok and not failures:
                self.lbl_status.setText(self.T["status_ready"])
                # 统一使用异步刷新（遮罩 + 后台进程）
                self.queue.start_async_refresh_for_target_change()
                self._maybe_refresh_active_outfit_preview()
            else:
                self.lbl_status.setText(self.T["status_failed"])
                if failures:
                    # 单个文件处理失败：把原因直接告诉用户（详情见 error_report）
                    self._report_outfit_failures(failures)

            def cleanup():
                try:
                    thread.quit()
                except Exception:
                    pass
                try:
                    thread.wait()
                except Exception:
                    pass
                try:
                    worker.deleteLater()
                except Exception:
                    pass
                try:
                    thread.deleteLater()
                except Exception:
                    pass
            QTimer.singleShot(200, cleanup)

        worker.finished_ok.connect(on_finished)
        thread.start()

    # ------------ failure reporting ------------

    def _report_outfit_failures(self, failures: list):
        """
        把批处理中被跳过的 outfit 汇总成一份报告并告知用户。

        单个 outfit 处理失败不再中断整批，因此最后需要明确汇报"哪些文件被跳过"。
        完整原因（含 traceback）写入 error_report/，弹窗里只列前若干条。
        """
        if not failures:
            return

        from .dialogs import show_warning
        from core.error_handler import write_outfit_failure_report

        log_path = ""
        try:
            log_path = write_outfit_failure_report(self.resource_dir, failures)
        except Exception:
            log_path = ""

        max_lines = 15
        lines = [
            "• {outfit} — {error}".format(
                outfit=item.get("outfit", "?"),
                error=item.get("error", ""),
            )
            for item in failures[:max_lines]
        ]
        if len(failures) > max_lines:
            lines.append("... (+{0})".format(len(failures) - max_lines))

        message = self.T.get(
            "batch_failures_message",
            "{count} outfit(s) could not be processed and were skipped:\n{list}",
        ).format(count=len(failures), list="\n".join(lines))

        if log_path:
            message += "\n\n" + self.T.get("error.log_path", "Log file:") + "\n" + log_path

        try:
            show_warning(
                self,
                message,
                self.T.get("batch_failures_title", "Skipped outfits"),
                T=self.T,
            )
        except Exception:
            pass

    # ------------ post-process refresh ------------

    def _refresh_queue_and_preview_after_process(self, previous_focus=None):
        pass

    def _maybe_refresh_active_outfit_preview(self):
        # In PF mode, viewer is managed by _refresh_viewer_for_pf_outfit
        if self._is_pf_outfit_mode():
            return
        viewer = getattr(self, "_mesh_viewer", None)
        if not viewer:
            return
        try:
            activated_info = self.queue._get_activated_info()
            if not activated_info:
                return
            original_path = activated_info.get("original_path")
            if not original_path:
                return

            # 实时重新计算当前 target body 对应的导出路径，
            # 避免使用树节点缓存的过期 exported_path
            load_path = self.queue._find_exported_file(original_path)
            if not load_path:
                # 如果不存在导出文件，回退到原始路径
                load_path = original_path
            if not os.path.isfile(load_path):
                return
        except Exception:
            return

        viewer.clear_prefix("outfit")
        viewer.load_mesh_into_viewer(
            path=load_path,
            name="outfit",
            color="orange",
            clear_first=False,
            auto_fit_camera=False,
        )

    # ------------ batch actions ------------

    def _is_outfit_completed_for_target(self, outfit_path: str, target_path: str) -> bool:
        if not self.output_dir or not self.original_outfit_dir or not target_path:
            return False
        from core.orchestrator import build_output_path_for_target
        try:
            base_path = build_output_path_for_target(
                self.output_dir,
                target_path,
                self.target_body_dir,
                self.original_outfit_dir,
                outfit_path,
            )
            base_name = base_path.rsplit(".", 1)[0] if base_path.lower().endswith((".pac", ".obj")) else base_path
            obj_path = base_name + ".obj"
            pac_path = base_name + ".pac"
            return os.path.isfile(obj_path) or os.path.isfile(pac_path)
        except Exception:
            return False

    def _is_pf_completed(self, outfit_path: str) -> bool:
        """Check if Penetration Fix output file already exists for the given outfit."""
        if not self.output_dir or not self.original_outfit_dir:
            return False
        try:
            pf_path = build_penetration_fix_output_path(
                self.output_dir, self.original_outfit_dir, outfit_path
            )
            return os.path.isfile(pf_path)
        except Exception:
            return False

    def _on_start(self):
        from .dialogs import show_warning
        if not self.original_body_path:
            show_warning(self, self.T["status_must_set_original_body"], T=self.T)
            return

        items = list(self._outfit_selected_files)
        if not items:
            show_warning(self, self.T["status_must_select_outfits"], T=self.T)
            return

        selected_targets = self._target_body_tree.get_selected_files()
        if len(selected_targets) == 0:
            show_warning(self, self.T["status_must_select_target_body"], T=self.T)
            return
        target_body_paths = list(selected_targets)

        self.btn_start.setEnabled(False)
        self.lbl_status.setText(self.T["status_starting"])

        fit_threshold = float(self.spin_fit_threshold.value())
        push_offset = float(self.spin_push_offset.value())

        QTimer.singleShot(
            50,
            lambda: self._run_process(
                items, target_body_paths, fit_threshold, push_offset
            ),
        )

    @pyqtSlot()
    def _run_pf_process(self, outfit_paths):
        """
        Run Penetration Fix batch processing without Target Body.
        Uses start_penetration_fix_for_outfits from orchestrator.
        """
        from core.orchestrator import start_penetration_fix_for_outfits

        pf_push_offset = float(self.spin_pf_push_offset.value())
        pf_max_iterations = self.edt_pf_max_iterations.get_value(
            default=ConfigManager.DEFAULT_PENETRATION_FIX_MAX_ITERATIONS
        )
        pf_smooth_iterations = self.edt_pf_smooth_iterations.get_value(
            default=ConfigManager.DEFAULT_PENETRATION_FIX_SMOOTH_ITERATIONS
        )
        max_workers = self.config.load_max_workers()
        char_id = self.active_char_id

        total_tasks = len(outfit_paths)

        # Progress dialog
        progress_dlg = BatchProgressDialog(self, T=self.T)
        progress_dlg.update_count(0, total_tasks)
        progress_dlg.set_busy(True)

        cancel_flag = {"cancelled": False}

        def on_cancel_requested():
            if not cancel_flag["cancelled"]:
                cancel_flag["cancelled"] = True
                try:
                    progress_dlg.close()
                except Exception:
                    pass

        progress_dlg.cancel_requested.connect(on_cancel_requested)

        def on_open_folder():
            folder = self.output_dir or os.path.join(self.resource_dir, "exported_outfit")
            try:
                if sys.platform == "win32":
                    os.startfile(folder)
                elif sys.platform == "darwin":
                    os.system(f'open "{folder}"')
                else:
                    os.system(f'xdg-open "{folder}"')
            except Exception:
                pass

        progress_dlg.open_folder_requested.connect(on_open_folder)

        class PFWorker(QObject):
            progress = pyqtSignal(int, int, str)
            finished = pyqtSignal(bool)

            def __init__(self, mw, outfits):
                super().__init__()
                self.mw = mw
                self.outfit_paths = outfits

            def run(self):
                try:
                    def cancel_callback():
                        return cancel_flag["cancelled"]

                    def make_progress_callback():
                        def _progress(current, total, name):
                            if cancel_flag["cancelled"]:
                                return
                            self.progress.emit(current + 1, total, name)
                        return _progress

                    ok = start_penetration_fix_for_outfits(
                        original_body_path=self.mw.original_body_path,
                        outfit_file_paths=self.outfit_paths,
                        outfit_root_dir=self.mw.original_outfit_dir,
                        output_directory=self.mw.output_dir,
                        char_id=char_id,
                        root_dir=self.mw.resource_dir,
                        push_offset=pf_push_offset,
                        max_iterations=pf_max_iterations,
                        smooth_iterations=pf_smooth_iterations,
                        max_workers=max_workers,
                        progress_callback=make_progress_callback(),
                        cancel_callback=cancel_callback,
                    )
                    self.finished.emit(ok)
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).error(
                        "PF batch error: %s", e, exc_info=True
                    )
                    self.finished.emit(False)

        thread = QThread()
        worker = PFWorker(self, outfit_paths)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)

        def on_prog(current, total, name):
            loading = getattr(self, "_loading", None)
            if loading and hasattr(loading, "label"):
                loading.label.setText(
                    self.T["processing_item"].format(
                        current=current, total=total, name=name
                    )
                )
            progress_dlg.update_count(current, total)

        worker.progress.connect(on_prog)

        def on_finished(ok):
            progress_dlg.set_busy(False)
            if ok:
                self.lbl_status.setText(self.T["status_pf_completed"])
                self.queue.start_async_refresh_for_target_change()
                self._maybe_refresh_active_outfit_preview()
                # Refresh Show Penetration Fix Outfit state after PF processing
                self._update_show_pf_outfit_enabled()
            else:
                self.lbl_status.setText(self.T["status_failed"])

            def cleanup():
                try:
                    thread.quit()
                except Exception:
                    pass
                try:
                    thread.wait()
                except Exception:
                    pass
                try:
                    worker.deleteLater()
                except Exception:
                    pass
                try:
                    thread.deleteLater()
                except Exception:
                    pass
            QTimer.singleShot(200, cleanup)

        worker.finished.connect(on_finished)
        thread.start()

    @pyqtSlot()
    def _run_process(
        self,
        outfit_paths,
        target_body_paths,
        fit_threshold,
        push_offset,
    ):
        # Run heavy batch processing in a background thread to keep UI responsive.
        skip_completed = self.chk_skip_completed.isChecked()

        effective_outfits_by_target = {}
        for target_body_path in target_body_paths:
            if skip_completed:
                effective = [
                    p for p in outfit_paths
                    if not self._is_outfit_completed_for_target(p, target_body_path)
                ]
            else:
                effective = outfit_paths
            effective_outfits_by_target[target_body_path] = effective

        total_deformation_tasks = sum(len(v) for v in effective_outfits_by_target.values())

        deform_algo = self.cmb_deform_algo.currentData() or "bsw"

        max_workers = self.config.load_max_workers()

        # Penetration Fix parameters for batch
        apply_pf = self.chk_use_penetration_fix.isChecked()
        pf_push_offset = float(self.spin_pf_push_offset.value())
        pf_max_iterations = self.edt_pf_max_iterations.get_value(
            default=ConfigManager.DEFAULT_PENETRATION_FIX_MAX_ITERATIONS
        )
        pf_smooth_iterations = self.edt_pf_smooth_iterations.get_value(
            default=ConfigManager.DEFAULT_PENETRATION_FIX_SMOOTH_ITERATIONS
        )

        # Filter PF outfit paths when skip_completed is enabled
        if apply_pf and skip_completed:
            pf_outfit_paths = [
                p for p in outfit_paths
                if not self._is_pf_completed(p)
            ]
        elif apply_pf:
            pf_outfit_paths = list(outfit_paths)
        else:
            pf_outfit_paths = []

        # Calculate total tasks: deformation + PF (if enabled)
        pf_task_count = len(pf_outfit_paths)
        total_tasks = total_deformation_tasks + pf_task_count

        # Progress dialog (non-modal so event loop is not blocked)
        progress_dlg = BatchProgressDialog(self, T=self.T)
        progress_dlg.update_count(0, total_tasks)
        progress_dlg.set_busy(True)

        cancel_flag = {"cancelled": False}

        def on_cancel_requested():
            if not cancel_flag["cancelled"]:
                cancel_flag["cancelled"] = True
                try:
                    progress_dlg.close()
                except Exception:
                    pass

        progress_dlg.cancel_requested.connect(on_cancel_requested)

        # Open Folder -> open exported_outfit directory
        def on_open_folder():
            folder = self.output_dir or os.path.join(self.resource_dir, "exported_outfit")
            try:
                if sys.platform == "win32":
                    os.startfile(folder)
                elif sys.platform == "darwin":
                    os.system(f'open "{folder}"')
                else:
                    os.system(f'xdg-open "{folder}"')
            except Exception:
                pass

        progress_dlg.open_folder_requested.connect(on_open_folder)

        # Worker runs in a separate QThread
        class BatchWorker(QObject):
            progress = pyqtSignal(int, int, str)  # current, total, name
            finished = pyqtSignal(bool, list)     # ok, skipped-outfit failures

            def __init__(self, mw, eff, targets, ft, po, tw, total_deformation_tasks,
                         pf_outfit_paths, apply_pf, pf_push_offset, pf_max_iterations,
                         pf_smooth_iterations):
                super().__init__()
                self.mw = mw
                self.effective = eff
                self.targets = targets
                self.fit_threshold = ft
                self.push_offset = po
                self.total_tasks = tw
                self.total_deformation_tasks = total_deformation_tasks
                self.pf_outfit_paths = pf_outfit_paths
                self.apply_pf = apply_pf
                self.pf_push_offset = pf_push_offset
                self.pf_max_iterations = pf_max_iterations
                self.pf_smooth_iterations = pf_smooth_iterations

            def run(self):
                try:
                    nonlocal cancel_flag
                    completed = 0
                    ok = True
                    # 单个 outfit 失败不中断整批，最后统一汇报
                    failures = []

                    def cancel_callback():
                        return cancel_flag["cancelled"]

                    def make_progress_callback():
                        nonlocal completed
                        def _progress(current: int, total: int, name: str):
                            nonlocal completed
                            if cancel_flag["cancelled"]:
                                return
                            completed += 1
                            self.progress.emit(completed, self.total_tasks, name)
                        return _progress

                    import logging
                    logger = logging.getLogger(__name__)

                    # 统一维护一个 OutfitIndexManager 实例，
                    # 避免每个 target 各自 load/save 导致覆盖。
                    shared_index = None
                    index_loaded_ok = False
                    try:
                        shared_index = OutfitIndexManager(
                            self.mw.resource_dir,
                            self.mw.output_dir,
                        )
                        shared_index.load(rebuild_on_failure=True)
                        index_loaded_ok = True
                    except Exception as e:
                        logger.error(
                            "Failed to load outfit_index for batch: %s", e, exc_info=True
                        )

                    # 记录是否有实际新增处理（用于避免无变更时覆盖索引）
                    any_processed = False

                    for target_body_path in self.targets:
                        effective_outfits = self.effective[target_body_path]
                        if not effective_outfits:
                            continue
                        if cancel_flag["cancelled"]:
                            ok = False
                            break

                        try:
                            cb = make_progress_callback()
                            target_ok = self.mw.orchestrator.start_batch_process_for_target(
                                original_body_path=self.mw.original_body_path,
                                target_body_path=target_body_path,
                                outfit_file_paths=effective_outfits,
                                outfit_root_dir=self.mw.original_outfit_dir,
                                output_directory=self.mw.output_dir,
                                target_body_root_dir=self.mw.target_body_dir,
                                fit_threshold=self.fit_threshold,
                                push_offset=self.push_offset,
                                root_dir=self.mw.resource_dir,
                                deform_algo=deform_algo,
                                progress_callback=cb,
                                cancel_callback=cancel_callback,
                                max_workers=max_workers,
                                index=shared_index,
                                save_index=False,
                                failures=failures,
                            )
                            if target_ok:
                                any_processed = True
                            if not target_ok:
                                ok = False
                        except Exception as e:
                            # 单个 target 失败不中断整体批处理，仅记录错误并继续
                            logger.error(
                                "Batch error for target %s: %s",
                                target_body_path,
                                e,
                                exc_info=True,
                            )
                            ok = False

                    # 仅在"加载成功且有实际新增处理"时才保存索引，
                    # 避免在全部 skip_completed 或加载失败时用空索引覆盖原有内容。
                    if shared_index is not None and index_loaded_ok and any_processed:
                        try:
                            shared_index.save()
                        except Exception as e:
                            logger.error(
                                "Failed to save outfit_index after batch: %s", e, exc_info=True
                            )

                    # Penetration Fix for checked outfits (runs once after all deformation)
                    if self.apply_pf and not cancel_flag["cancelled"]:
                        try:
                            from core.orchestrator import start_penetration_fix_for_outfits

                            def pf_progress_callback(current, total, name):
                                if cancel_flag["cancelled"]:
                                    return
                                # PF progress is offset by deformation task count
                                pf_offset = self.total_deformation_tasks
                                self.progress.emit(pf_offset + current + 1, self.total_tasks, name)

                            pf_ok = start_penetration_fix_for_outfits(
                                original_body_path=self.mw.original_body_path,
                                outfit_file_paths=self.pf_outfit_paths,
                                outfit_root_dir=self.mw.original_outfit_dir,
                                output_directory=self.mw.output_dir,
                                char_id=self.mw.active_char_id,
                                root_dir=self.mw.resource_dir,
                                push_offset=self.pf_push_offset,
                                max_iterations=self.pf_max_iterations,
                                smooth_iterations=self.pf_smooth_iterations,
                                max_workers=max_workers,
                                progress_callback=pf_progress_callback,
                                cancel_callback=cancel_callback,
                                failures=failures,
                            )
                            if not pf_ok:
                                ok = False
                        except Exception as e:
                            logger.error(
                                "Penetration Fix batch error in batch processing: %s", e, exc_info=True
                            )
                            ok = False

                    ok = ok and not cancel_flag["cancelled"]
                    self.finished.emit(ok, failures)
                except Exception as e:
                    import traceback as _tb
                    import sys as _sys
                    tb_text = "".join(_tb.format_exception(*_sys.exc_info()))
                    # 在后台线程中写入错误日志
                    try:
                        from core.error_handler import write_thread_error_report
                        write_thread_error_report(
                            root_dir=self.mw.resource_dir,
                            error_message=f"BatchWorker error: {e}",
                            tb_text=tb_text,
                            prefix="batch_error",
                        )
                    except Exception:
                        pass
                    self.finished.emit(False, failures)

        thread = QThread()
        worker = BatchWorker(
            self,
            effective_outfits_by_target,
            target_body_paths,
            fit_threshold,
            push_offset,
            total_tasks,
            total_deformation_tasks,
            pf_outfit_paths,
            apply_pf,
            pf_push_offset,
            pf_max_iterations,
            pf_smooth_iterations,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)

        # Progress: update dialog from worker signals
        def on_progress(completed: int, total: int, name: str):
            if cancel_flag["cancelled"]:
                return
            try:
                progress_dlg.update_count(completed, total)
            except Exception:
                pass

        worker.progress.connect(on_progress)

        # When batch work is finished
        def on_finished(ok: bool, failures: list = None):
            failures = failures or []
            nonlocal cancel_flag
            try:
                progress_dlg.set_busy(False)
            except Exception:
                pass

            if cancel_flag["cancelled"]:
                try:
                    progress_dlg.update_count(0, total_tasks)
                except Exception:
                    pass
                try:
                    progress_dlg.close()
                except Exception:
                    pass
                self.lbl_status.setText(
                    self.T.get("status_cancelled", "Batch processing cancelled.")
                )
            elif ok:
                try:
                    progress_dlg.update_count(total_tasks, total_tasks)
                except Exception:
                    pass
                # Now show dialog modally after work is done
                progress_dlg.exec()
                if failures:
                    # 有文件被跳过：汇报清单 + 日志路径，状态栏提示"部分完成"
                    self._report_outfit_failures(failures)
                    self.lbl_status.setText(
                        self.T.get(
                            "status_done_partial",
                            "Done, but {count} outfit(s) were skipped. Output: {dir}",
                        ).format(count=len(failures), dir=self.output_dir)
                    )
                else:
                    self.lbl_status.setText(
                        self.T["status_done"].format(dir=self.output_dir)
                    )
                # 统一使用异步刷新（遮罩 + 后台进程）
                self.queue.start_async_refresh_for_target_change()
                self._maybe_refresh_active_outfit_preview()
                # Refresh Show Penetration Fix Outfit state after PF processing
                if apply_pf:
                    self._update_show_pf_outfit_enabled()
            else:
                try:
                    progress_dlg.update_count(0, total_tasks)
                except Exception:
                    pass
                progress_dlg.exec()
                if failures:
                    self._report_outfit_failures(failures)
                self.lbl_status.setText(self.T["status_failed"])

            self.btn_start.setEnabled(True)

            # Clean up thread in a delayed manner to avoid "Destroyed while thread is still running"
            def cleanup():
                try:
                    thread.quit()
                except Exception:
                    pass
                try:
                    thread.wait()
                except Exception:
                    pass
                try:
                    worker.deleteLater()
                except Exception:
                    pass
                try:
                    thread.deleteLater()
                except Exception:
                    pass
            QTimer.singleShot(200, cleanup)

        worker.finished.connect(on_finished)

        thread.start()

        # Show progress dialog (non-modal) while processing
        progress_dlg.show()

    # ------------ loading helpers ------------

    def _hide_loading(self):
        loading = getattr(self, "_loading", None)
        if loading:
            def cleanup():
                try:
                    loading.hide()
                except Exception:
                    pass
                try:
                    loading.deleteLater()
                except Exception:
                    pass
            QTimer.singleShot(150, cleanup)
            self._loading = None

    # ------------ events ------------

    def closeEvent(self, event):
        self._save_camera_position()

        try:
            geo = self.geometry()
            self.config.save_window_size(geo.width(), geo.height())
        except Exception:
            pass

        try:
            if hasattr(self, "_loading") and self._loading:
                self._loading.close()
        except Exception:
            pass
        super().closeEvent(event)