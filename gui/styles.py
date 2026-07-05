"""
Body Slider Outfitter - 样式与主题统一管理模块

职责：
- 集中管理所有颜色、组件样式、全局 QSS。
- 其它模块只引用，不自行内联样式。
- 风格完全对齐 Body Slider Pro。
"""

# ==========================================
# 1. 字体
# ==========================================
FONT_FAMILY = "Microsoft YaHei, Segoe UI, sans-serif"

# ==========================================
# 2. 颜色令牌
# ==========================================

# Backgrounds
COLOR_BG_MAIN = "#211814"
COLOR_BG_PANEL = "#2a1d18"
COLOR_BG_SURFACE = "#35241c"
COLOR_BG_HOVER = "#443025"
COLOR_BG_HOVER_SOFT = "#4e362b"
COLOR_BG_ELEVATED = "#3e2a20"
COLOR_BG_INPUT = "#1b130f"
COLOR_BG_PRESS = "#2b1d17"

# Accents
COLOR_ACCENT = "#c56d43"
COLOR_ACCENT_LIGHT = "#d98a4f"
COLOR_ACCENT_HOT = "#f07b61"
COLOR_ACCENT_FOCUS = "#e07a36"

# Borders
COLOR_BORDER = "#513929"
COLOR_BORDER_ACCENT = "#6b4932"

# Text
COLOR_TEXT = "#d9c0aa"
COLOR_TEXT_BRIGHT = "#f4ddc4"
COLOR_TEXT_DIM = "#a98c77"
COLOR_TEXT_MUTED = "#7a6a5a"
COLOR_TEXT_SEPIA = "#6b5b50"
COLOR_TEXT_WHITE = "#ffffff"

# Semantic
COLOR_ERROR = "#ff6b6b"
COLOR_CLOSE_HOT = "#c53e2c"
COLOR_CLOSE_HOVER = "#e04b3e"

# Completed / success (for "done" outfit items)
COLOR_COMPLETED = "#206040"
COLOR_COMPLETED_BORDER = "#26a06a"
COLOR_COMPLETED_TEXT = "#a8ffc8"

# PF badge (green label for penetration-fix marker)
COLOR_PF_BADGE = "#4ade80"

# ==========================================
# 3. 标题栏 / 窗口控制样式
# ==========================================

TITLE_BAR_WIDGET_STYLE = f"""
QWidget#TitleBarWidget {{
    background-color: {COLOR_BG_MAIN};
    border: none;
}}
"""

TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
"""

TITLE_SEP_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_SEPIA};
    font-size: 13px;
    padding: 0px;
}}
"""

TITLE_SUB_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_SEPIA};
    font-size: 13px;
    padding: 0px;
}}
"""

LANG_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_DIM};
    font-size: 12px;
    font-weight: normal;
    padding: 0px 2px;
    letter-spacing: 0px;
}}
"""

LANG_COMBO_STYLE = f"""
QComboBox {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 4px;
    font-size: 12px;
    font-weight: normal;
    letter-spacing: 0px;
}}
QComboBox::drop-down {{
    border: none;
    width: 0px;
}}
QComboBox::down-arrow {{
    image: none;
}}
QComboBox QAbstractItemView {{
    background-color: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    outline: none;
    selection-background-color: transparent;
    selection-color: {COLOR_TEXT_BRIGHT};
}}
QComboBox QAbstractItemView::item {{ padding: 4px 6px; }}
QComboBox QAbstractItemView::item:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
}}
QComboBox QAbstractItemView::item:selected {{
    background-color: transparent;
    color: {COLOR_TEXT_BRIGHT};
    border-left: 2px solid {COLOR_ACCENT};
    padding-left: 4px;
}}
QComboBox QAbstractItemView::item:selected:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
    border-left: 2px solid {COLOR_ACCENT};
    padding-left: 4px;
}}
"""

# Algorithm selector combobox: same visual style as LANG_COMBO_STYLE, slightly larger font
DEFORM_ALGO_COMBO_STYLE = f"""
QComboBox {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 6px;
    font-size: 13px;
    font-weight: normal;
    letter-spacing: 0px;
}}
QComboBox::drop-down {{
    border: none;
    width: 0px;
}}
QComboBox QAbstractItemView {{
    background-color: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    outline: none;
    selection-background-color: transparent;
    selection-color: {COLOR_TEXT_BRIGHT};
}}
QComboBox QAbstractItemView::item {{ padding: 4px 6px; }}
QComboBox QAbstractItemView::item:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
}}
QComboBox QAbstractItemView::item:selected {{
    background-color: transparent;
    color: {COLOR_TEXT_BRIGHT};
    border-left: 2px solid {COLOR_ACCENT};
    padding-left: 4px;
}}
QComboBox QAbstractItemView::item:selected:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
    border-left: 2px solid {COLOR_ACCENT};
    padding-left: 4px;
}}
"""

WINDOW_CONTROL_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
"""

WINDOW_CONTROL_SMALL_STYLE = WINDOW_CONTROL_STYLE.replace("font-size: 14px;", "font-size: 12px;")

WINDOW_CLOSE_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: {COLOR_CLOSE_HOT};
    border-color: {COLOR_ACCENT_HOT};
    color: {COLOR_TEXT_WHITE};
}}
"""

# ==========================================
# 4. Loading 样式
# ==========================================

LOADING_OVERLAY_ROOT_STYLE = (
    "QWidget#LoadingOverlayRoot { "
    "background-color: rgba(33,24,20,255); "
    "border: none; }"
)

LOADING_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 16px;
    font-weight: bold;
    background-color: transparent;
}}
"""

# ==========================================
# 4.5 输入框统一样式（路径 / 数值）
# ==========================================

PATH_INPUT_STYLE = f"""
QLineEdit {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 6px;
    font-size: 12px;
    height: 28px;
}}
QLineEdit:focus {{
    border: 1px solid {COLOR_ACCENT};
}}
"""

PATH_INPUT_READONLY_STYLE = f"""
QLineEdit {{
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    background: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_DIM};
    padding: 0 6px;
    font-size: 12px;
    height: 28px;
}}
"""

SPINBOX_STYLE = f"""
QDoubleSpinBox,
QSpinBox {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 6px;
    height: 28px;
    font-size: 12px;
}}
QDoubleSpinBox::up-button,
QDoubleSpinBox::down-button,
QSpinBox::up-button,
QSpinBox::down-button {{
    width: 0;
}}
"""

PARAM_INPUT_STYLE = f"""
QLineEdit {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 6px;
    font-size: 12px;
    height: 28px;
}}
QLineEdit:focus {{
    border: 1px solid {COLOR_ACCENT};
}}
"""

BTN_PRIMARY_STYLE = f"""
QPushButton#btn_base_primary {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 14px;
    height: 36px;
    min-height: 36px;
}}
QPushButton#btn_base_primary:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_base_primary:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_PRIMARY_GREEN_STYLE = f"""
QPushButton#btn_base_primary_green {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: #543322;
    font-size: 14px;
    height: 36px;
    min-height: 36px;
}}
QPushButton#btn_base_primary_green:hover {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_base_primary_green:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_SECONDARY_STYLE = f"""
QPushButton#btn_base_secondary {{
    color: {COLOR_TEXT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 12px;
    height: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton#btn_base_secondary:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_base_secondary:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_DIALOG_PRIMARY_STYLE = f"""
QDialog[isDarkMessageBox="true"] QPushButton#btn_dialog_primary {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 8px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_ELEVATED};
    font-size: 13px;
    height: 32px;
    min-height: 32px;
}}
QDialog[isDarkMessageBox="true"] QPushButton#btn_dialog_primary:hover {{
    background-color: {COLOR_BG_HOVER_SOFT};
    border-color: {COLOR_ACCENT};
}}
QDialog[isDarkMessageBox="true"] QPushButton#btn_dialog_primary:pressed {{
    background-color: {COLOR_BG_PANEL};
}}
"""

BTN_DIALOG_SECONDARY_STYLE = f"""
QPushButton#btn_dialog_secondary {{
    color: {COLOR_TEXT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: {COLOR_BG_ELEVATED};
    font-size: 12px;
    height: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton#btn_dialog_secondary:hover {{
    background-color: {COLOR_BG_HOVER_SOFT};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_dialog_secondary:pressed {{
    background-color: {COLOR_BG_PANEL};
}}
"""

BTN_DELETE_STYLE = f"""
QPushButton#btn_del_base {{
    color: {COLOR_TEXT_BRIGHT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: #543322;
    font-size: 12px;
    height: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton#btn_del_base:hover {{
    background-color: {COLOR_ACCENT_HOT};
    border-color: {COLOR_ACCENT_HOT};
}}
QPushButton#btn_del_base:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_RESET_CAM_STYLE = f"""
QPushButton#btn_reset_cam {{
    color: {COLOR_TEXT_BRIGHT};
    border-radius: 4px;
    border: 1px solid rgba(107,73,50,180);
    padding: 0 8px;
    height: 36px;
    font-size: 12px;
    background-color: rgba(35,25,18,220);
}}
QPushButton#btn_reset_cam:hover {{
    background-color: rgba(68,48,37,240);
}}
"""

BTN_WIREFRAME_STYLE = f"""
QPushButton#btn_wireframe {{
    color: {COLOR_TEXT_BRIGHT};
    border-radius: 4px;
    border: 1px solid rgba(107,73,50,180);
    padding: 0 8px 0 22px;
    height: 36px;
    font-size: 12px;
    background-color: rgba(35,25,18,220);
}}
QPushButton#btn_wireframe:hover {{
    background-color: rgba(68,48,37,240);
}}
"""

# ==========================================
# 9. Gray-out helper for disabled controls
# ==========================================

SDF_DISABLED_TEXT_COLOR = "#7a6a5a"
SDF_DISABLED_BORDER_COLOR = "#513929"
SDF_DISABLED_INPUT_BG = "#1b130f"
SDF_DISABLED_BUTTON_BG = "#35241c"

SDF_DISABLED_LABEL_STYLE = (
    f"QLabel {{ "
    f"color: {SDF_DISABLED_TEXT_COLOR} !important; "
    f"background: transparent; "
    f"border: none; "
    f"}}"
)

SDF_DISABLED_INPUT_STYLE = (
    f"QLineEdit, QDoubleSpinBox, QSpinBox {{ "
    f"color: {SDF_DISABLED_TEXT_COLOR} !important; "
    f"background-color: {SDF_DISABLED_INPUT_BG} !important; "
    f"border: 1px solid {SDF_DISABLED_BORDER_COLOR} !important; "
    f"}}"
)

SDF_DISABLED_CHECKBOX_STYLE = (
    f"QCheckBox {{ "
    f"color: {SDF_DISABLED_TEXT_COLOR} !important; "
    f"}}"
)

SDF_DISABLED_BUTTON_STYLE = (
    f"QPushButton, QPushButton#btn_base_secondary {{ "
    f"color: {SDF_DISABLED_TEXT_COLOR} !important; "
    f"background-color: {SDF_DISABLED_BUTTON_BG} !important; "
    f"border-color: {SDF_DISABLED_BORDER_COLOR} !important; "
    f"}}"
)

SDF_ENABLED_INPUT_STYLE = (
    f"QLineEdit, QDoubleSpinBox, QSpinBox {{ "
    f"color: {COLOR_TEXT} !important; "
    f"background-color: {COLOR_BG_INPUT} !important; "
    f"border: 1px solid {COLOR_BORDER_ACCENT} !important; "
    f"}}"
)

SDF_ENABLED_CHECKBOX_STYLE = (
    f"QCheckBox {{ "
    f"color: {COLOR_TEXT} !important; "
    f"}}"
)

SDF_ENABLED_BUTTON_STYLE = (
    f"QPushButton, QPushButton#btn_base_secondary {{ "
    f"color: {COLOR_TEXT_BRIGHT} !important; "
    f"background-color: {COLOR_BG_SURFACE} !important; "
    f"border-color: {COLOR_BORDER_ACCENT} !important; "
    f"}} "
    f"QPushButton:hover, QPushButton#btn_base_secondary:hover {{ "
    f"background-color: {COLOR_BG_HOVER} !important; "
    f"border-color: {COLOR_ACCENT} !important; "
    f"}} "
    f"QPushButton:pressed, QPushButton#btn_base_secondary:pressed {{ "
    f"background-color: {COLOR_BG_PRESS} !important; "
    f"}}"
)


def apply_gray_style(widget, gray: bool):
    """
    对组内控件应用灰显样式。
    - gray=True: 关闭时的灰暗样式。
    - gray=False: 恢复启用时的正常样式。
    """
    from PyQt6.QtWidgets import (
        QLabel, QLineEdit, QDoubleSpinBox,
        QSpinBox, QCheckBox, QPushButton
    )

    if isinstance(widget, QLabel):
        widget.setStyleSheet(SDF_DISABLED_LABEL_STYLE if gray else "")
    elif isinstance(widget, (QLineEdit, QDoubleSpinBox, QSpinBox)):
        widget.setStyleSheet(SDF_DISABLED_INPUT_STYLE if gray else SDF_ENABLED_INPUT_STYLE)
    elif isinstance(widget, QCheckBox):
        widget.setStyleSheet(SDF_DISABLED_CHECKBOX_STYLE if gray else SDF_ENABLED_CHECKBOX_STYLE)
    elif isinstance(widget, QPushButton):
        widget.setStyleSheet(SDF_DISABLED_BUTTON_STYLE if gray else SDF_ENABLED_BUTTON_STYLE)
    else:
        widget.setStyleSheet("")


VIEWER_BOTTOM_BAR_STYLE = "QWidget { background: transparent; border: none; }"

BTN_TREE_CONTROL_STYLE = f"""
QPushButton#btn_tree_control {{
    color: {COLOR_TEXT};
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0;
    background-color: {COLOR_BG_SURFACE};
    font-size: 10px;
    min-width: 18px;
    max-width: 18px;
    min-height: 18px;
    max-height: 18px;
}}
QPushButton#btn_tree_control:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_tree_control:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_REFRESH_STYLE = f"""
QPushButton#btn_refresh {{
    color: {COLOR_TEXT};
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0;
    background-color: {COLOR_BG_SURFACE};
    font-size: 10px;
    min-width: 18px;
    max-width: 18px;
    min-height: 18px;
    max-height: 18px;
}}
QPushButton#btn_refresh:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_refresh:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

# Queue refresh overlay (semi-transparent, covers only the tree)
QUEUE_REFRESH_OVERLAY_STYLE = (
    "QWidget#QueueRefreshOverlay {"
    "background-color: rgba(20,14,10,180);"
    "border: 1px solid rgba(107,73,50,180);"
    "border-radius: 4px;"
    "}"
)

QUEUE_REFRESH_LABEL_STYLE = f"""
QLabel#QueueRefreshLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 14px;
    font-weight: bold;
    background: transparent;
}}
"""

BTN_RESET_STYLE = f"""
QPushButton#btn_reset {{
    color: {COLOR_TEXT};
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 6px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 10px;
    min-height: 18px;
    max-height: 18px;
}}
QPushButton#btn_reset:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_reset:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_REVERT_STYLE = f"""
QPushButton#btn_revert {{
    color: {COLOR_ACCENT_HOT};
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 6px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 10px;
    min-height: 18px;
    max-height: 18px;
}}
QPushButton#btn_revert:hover {{
    background-color: {COLOR_ACCENT_HOT};
    color: {COLOR_TEXT_WHITE};
    border-color: {COLOR_ACCENT_HOT};
}}
QPushButton#btn_revert:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_DELETE_PF_STYLE = f"""
QPushButton#btn_delete_pf {{
    color: {COLOR_CLOSE_HOT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 12px;
    height: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton#btn_delete_pf:hover {{
    background-color: {COLOR_CLOSE_HOT};
    border-color: {COLOR_ACCENT_HOT};
    color: {COLOR_TEXT_WHITE};
}}
QPushButton#btn_delete_pf:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_SELECT_ALL_STYLE = f"""
QPushButton#btn_select_all {{
    color: {COLOR_TEXT};
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 6px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 10px;
    min-height: 18px;
    max-height: 18px;
}}
QPushButton#btn_select_all:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_select_all:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

BTN_DESELECT_ALL_STYLE = f"""
QPushButton#btn_deselect_all {{
    color: {COLOR_TEXT};
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 6px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 10px;
    min-height: 18px;
    max-height: 18px;
}}
QPushButton#btn_deselect_all:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_deselect_all:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

WARNING_LABEL_STYLE = f"""
color: {COLOR_ACCENT_HOT};
font-size: 12px;
font-weight: bold;
background: rgba(240,123,97,0.08);
border-radius: 4px;
padding: 4px 6px;
border: 1px solid {COLOR_BORDER_ACCENT};
"""

# ==========================================
# 6. 对话框样式
# ==========================================

DIALOG_CONTENT_BG = f"QWidget {{ background-color: {COLOR_BG_SURFACE}; }}"

DIALOG_INPUT_STYLE = f"""
QLineEdit {{
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    padding: 0 4px;
}}
"""

DIALOG_TEXT_LABEL_STYLE = f"QLabel {{ color: {COLOR_TEXT}; font-size: 13px; padding: 0; margin: 0; }}"

TITLE_BAR_TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_WHITE};
    font-size: 13px;
    font-weight: bold;
    padding: 0; margin: 0;
    background: transparent;
}}
"""

TITLE_BAR_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER_SOFT};
    border-color: {COLOR_ACCENT};
}}
"""

TITLE_BAR_CLOSE_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: {COLOR_CLOSE_HOT};
    color: {COLOR_TEXT_WHITE};
    border-color: {COLOR_ACCENT_HOT};
}}
"""

TITLE_BAR_WIDGET_DIALOG_STYLE = f"QWidget#customTitleBar {{ background-color: {COLOR_ACCENT}; }}"

DARK_MESSAGEBOX_TITLE_BAR_STYLE = f"""
QWidget#customTitleBar {{
    background-color: {COLOR_ACCENT};
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}}
"""

DARK_MESSAGEBOX_TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 13px;
    font-weight: bold;
    padding: 0;
    margin: 0;
    background: transparent;
}}
"""

DARK_MESSAGEBOX_CLOSE_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: {COLOR_CLOSE_HOT};
    color: {COLOR_TEXT_WHITE};
    border-color: {COLOR_ACCENT_HOT};
}}
"""

DARK_MESSAGEBOX_CONTENT_WIDGET_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_SURFACE};
    border-bottom-left-radius: 8px;
    border-bottom-right-radius: 8px;
}}
"""

DARK_MESSAGEBOX_TEXT_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT};
    font-size: 13px;
    padding: 0;
    margin: 0;
    qproperty-textInteractionFlags: 0x0002 | 0x0080;
}}
"""

DARK_MESSAGEBOX_ICON_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 16px;
    padding-top: 2px;
}}
"""

DARK_MESSAGEBOX_ICON_LABEL_WARNING_STYLE = f"""
QLabel {{
    color: {COLOR_ACCENT_HOT};
    font-size: 16px;
    padding-top: 2px;
}}
"""

DARK_MESSAGEBOX_OK_BUTTON_STYLE = f"""
QPushButton#btn_dialog_primary {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 13px;
}}
QPushButton#btn_dialog_primary:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
"""

# ==========================================
# 6.05 弹窗统一标题栏样式 (用于 DialogFramelessMixin)
# ==========================================

DIALOG_TITLE_BAR_STYLE = f"""
QWidget#customTitleBar {{
    background-color: {COLOR_ACCENT};
    border: none;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
}}
"""

DIALOG_TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 13px;
    font-weight: bold;
    padding: 0;
    margin: 0;
    background: transparent;
}}
"""

DIALOG_CLOSE_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: {COLOR_CLOSE_HOT};
    color: {COLOR_TEXT_WHITE};
    border-color: {COLOR_ACCENT_HOT};
}}
"""

# ==========================================
# 6.1 确认导入对话框样式（与 DARK_MESSAGEBOX 同套主题）
# ==========================================

CONFIRM_DIALOG_TITLE_BAR_STYLE = DARK_MESSAGEBOX_TITLE_BAR_STYLE

CONFIRM_DIALOG_TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 13px;
    font-weight: bold;
    padding: 0;
    margin: 0;
    background: transparent;
}}
"""

CONFIRM_DIALOG_CLOSE_BUTTON_STYLE = DARK_MESSAGEBOX_CLOSE_BUTTON_STYLE

CONFIRM_DIALOG_CONTENT_WIDGET_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_SURFACE};
    border-bottom-left-radius: 8px;
    border-bottom-right-radius: 8px;
}}
"""

CONFIRM_DIALOG_TEXT_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT};
    font-size: 13px;
    padding: 0;
    margin: 0;
}}
"""

CONFIRM_DIALOG_OK_BUTTON_STYLE = f"""
QPushButton#btn_confirm_ok {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_ACCENT};
    font-size: 13px;
    height: 32px;
    min-height: 32px;
}}
QPushButton#btn_confirm_ok:hover {{
    background-color: {COLOR_ACCENT_LIGHT};
    border-color: {COLOR_ACCENT_LIGHT};
}}
"""

CONFIRM_DIALOG_CANCEL_BUTTON_STYLE = f"""
QPushButton#btn_confirm_cancel {{
    color: {COLOR_TEXT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 13px;
    height: 32px;
    min-height: 32px;
}}
QPushButton#btn_confirm_cancel:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
"""

# ==========================================
# 6.2 确认导入对话框: 路径列表样式
# ==========================================

CONFIRM_DIALOG_PATH_LIST_STYLE = f"""
QListWidget {{
    color: {COLOR_TEXT};
    font-size: 12px;
    background-color: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    padding: 4px 6px;
    margin: 0;
}}
QListWidget::item {{
    padding: 2px 4px;
    color: {COLOR_ACCENT_HOT};
}}
QListWidget QScrollBar:vertical {{
    background-color: {COLOR_BG_INPUT};
    width: 8px;
    border: none;
    border-radius: 4px;
}}
QListWidget QScrollBar::handle:vertical {{
    background-color: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-height: 20px;
}}
QListWidget QScrollBar::handle:vertical:hover {{
    background-color: {COLOR_ACCENT};
}}
QListWidget QScrollBar::add-line:vertical,
QListWidget QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""

CONFIRM_DIALOG_PATH_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_DIM};
    font-size: 12px;
    padding: 0;
    margin: 0;
}}
"""

# ==========================================
# 7. 分割线样式
# ==========================================

SECTION_SEPARATOR_STYLE = f"""
QFrame {{
    max-height: 1px;
    background-color: {COLOR_BORDER};
    border: none;
}}
"""

# ==========================================
# 8. 面板 / 布局相关样式
# ==========================================

SECTION_TITLE_STYLE = f"""
    font-size: 14px;
    font-weight: bold;
    color: {COLOR_TEXT_BRIGHT};
    background: transparent;
    padding: 0;
    margin: 0;
"""

HINT_LABEL_STYLE = f"""
    font-size: 12px;
    color: {COLOR_TEXT_MUTED};
    background: transparent;
    padding: 0;
    margin: 0;
"""

# PF description label at the top of Penetration Fix panel
PF_DESCRIPTION_LABEL_STYLE = f"""
    font-size: 11px;
    color: {COLOR_TEXT_MUTED};
    background: transparent;
    padding: 0;
    margin: 0;
"""

STATUS_LABEL_STYLE = f"""
    font-size: 12px;
    color: {COLOR_TEXT_DIM};
    background: transparent;
    padding: 0;
    margin: 0;
"""

PARAM_HINT_LABEL_STYLE = f"""
    font-size: 10px;
    color: {COLOR_TEXT_MUTED};
    background: transparent;
    padding: 0;
    margin: 0;
"""

INFO_PANEL_TITLE_STYLE = f"""
    font-size: 16px;
    font-weight: bold;
    color: {COLOR_TEXT_BRIGHT};
    background: transparent;
    padding: 0;
    margin: 0;
"""

INFO_PANEL_DESC_STYLE = f"""
    font-size: 12px;
    color: {COLOR_TEXT};
    background: transparent;
    padding: 0;
    margin: 0;
"""

INFO_PANEL_INFO_STYLE = f"""
    font-size: 12px;
    color: {COLOR_TEXT_MUTED};
    background: transparent;
    padding: 0;
    margin: 0;
"""

# ==========================================
# 8. 全局 QSS 样式表
# ==========================================

STYLE_SHEET = f"""
/* Crimson Desert theme */
QMainWindow {{ background-color: {COLOR_BG_MAIN}; }}
QWidget {{ background-color: {COLOR_BG_MAIN}; color: {COLOR_TEXT}; font-family: "{FONT_FAMILY}"; }}
QLabel {{ color: {COLOR_TEXT}; background: transparent; }}

/* Tooltip */
QToolTip {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 12px;
}}

/* Ensure content inside card groups uses card background, not main background */
QGroupBox#section_card_group QWidget {{
    background-color: transparent;
    border: none;
}}
QGroupBox#section_card_group QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    background: transparent;
    border: none;
}}
QGroupBox#section_card_group QPushButton {{
    color: {COLOR_TEXT_BRIGHT};
    background-color: {COLOR_BG_SURFACE};
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    padding: 0 8px;
    font-size: 13px;
}}
QGroupBox#section_card_group QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QGroupBox#section_card_group QHBoxLayout,
QGroupBox#section_card_group QVBoxLayout {{
    background: transparent;
}}

/* GroupBox panels (generic) */
QGroupBox {{
    font-weight: bold; font-size: 14px;
    border: 1px solid {COLOR_BORDER};
    border-radius: 5px;
    margin-top: 15px; padding-top: 15px;
    background-color: {COLOR_BG_PANEL};
    color: {COLOR_TEXT_BRIGHT};
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {COLOR_TEXT_BRIGHT}; }}

/* Card-style section GroupBox (section_card_group) */
QGroupBox#section_card_group {{
    font-weight: bold; font-size: 14px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 6px;
    margin-top: 12px; padding-top: 14px;
    background-color: {COLOR_BG_PANEL};
    color: {COLOR_TEXT_BRIGHT};
}}
QGroupBox#section_card_group::title {{
    subcontrol-origin: margin;
    left: 10px;
    color: {COLOR_TEXT_BRIGHT};
}}
/* Nested widgets inside section_card_group should be transparent */
QGroupBox#section_card_group QWidget {{
    background-color: transparent;
}}
QGroupBox#section_card_group QLabel {{
    background: transparent;
}}


/* ScrollArea */
QScrollArea {{ background-color: {COLOR_BG_MAIN}; }}
QScrollArea > QWidget {{ background-color: {COLOR_BG_MAIN}; }}
QScrollArea QWidget {{ background-color: {COLOR_BG_MAIN}; }}

/* Dialogs */
QDialog[isDialog="true"], QDialog[isDarkMessageBox="true"] {{
    background-color: {COLOR_BG_PANEL};
    color: {COLOR_TEXT};
}}
QDialog[isDialog="true"] QWidget,
QDialog[isDarkMessageBox="true"] QWidget {{
    background-color: {COLOR_BG_PANEL};
}}

/* Custom title bar for dialogs (orange header) */
QWidget#customTitleBar {{
    background-color: {COLOR_ACCENT};
}}

/* Inputs */
QLineEdit {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 4px;
}}
QLineEdit:focus {{
    border: 1px solid {COLOR_ACCENT};
}}

/* ListWidget (for queue) - aligned with Target Body */
QListWidget {{
    background-color: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    padding: 4px;
    outline: none;
    font-size: 12px;
}}
QListWidget::item {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BG_ELEVATED};
    border-radius: 4px;
    margin: 2px 0px;
    padding: 4px 8px;
    color: {COLOR_TEXT};
    outline: none;
    font-size: 12px;
}}
QListWidget::item:hover {{
    background-color: {COLOR_BG_HOVER};
    border: 1px solid {COLOR_ACCENT};
    outline: none;
}}
QListWidget::item:selected {{
    background-color: {COLOR_BG_ELEVATED};
    border: 1px solid {COLOR_ACCENT};
    color: {COLOR_TEXT_BRIGHT};
    outline: none;
}}

/* TreeWidget (for Target Body) - aligned with Outfit Queue style */
/* show-decoration-selected: 0 ensures checkbox is NOT covered by selection background */
QTreeWidget {{
    background-color: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    padding: 4px;
    font-size: 12px;
    color: {COLOR_TEXT};
    outline: none;
    selection-background-color: transparent;
    show-decoration-selected: 0;
}}
QTreeWidget::item {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BG_ELEVATED};
    border-radius: 4px;
    margin: 2px 0px;
    padding: 4px 8px;
    color: {COLOR_TEXT};
    outline: none;
}}
QTreeWidget::item:hover {{
    background-color: {COLOR_BG_HOVER};
    border: 1px solid {COLOR_ACCENT};
    outline: none;
}}
QTreeWidget::item:selected {{
    background-color: rgba(197,109,67,50);
    border: 1px solid {COLOR_ACCENT};
    color: {COLOR_TEXT_BRIGHT};
    outline: none;
}}
/* Built-in checkbox indicator (ItemIsUserCheckable) inside QTreeWidget */
QTreeWidget::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_INPUT};
}}
QTreeWidget::indicator:hover {{
    border-color: {COLOR_ACCENT};
    background-color: {COLOR_BG_HOVER};
}}
QTreeWidget::indicator:checked {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QTreeWidget::indicator:checked:hover {{
    background-color: {COLOR_ACCENT_HOT};
    border-color: {COLOR_ACCENT_HOT};
}}
QTreeWidget::indicator:unchecked {{
    background-color: {COLOR_BG_INPUT};
    border-color: {COLOR_BORDER_ACCENT};
}}
QTreeWidget::indicator:selected {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_INPUT};
}}
QTreeWidget::indicator:selected:checked {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QTreeView,
QTreeWidget {{
    outline: none;
}}

/* Tree branch / indentation lines */
QTreeView::branch,
QTreeWidget::branch {{
    background: transparent;
    border-image: none;
}}

QTreeView::branch:has-siblings:!adjoins-item,
QTreeWidget::branch:has-siblings:!adjoins-item {{
    border-right: 1px solid {COLOR_BORDER_ACCENT};
    margin-right: 8px;
}}

QTreeView::branch:has-siblings:adjoins-item,
QTreeWidget::branch:has-siblings:adjoins-item {{
    border-right: 1px solid {COLOR_BORDER_ACCENT};
    border-bottom: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 0 0 0 4px;
    margin-right: 8px;
}}

QTreeView::branch:!has-children:!has-siblings:adjoins-item,
QTreeWidget::branch:!has-children:!has-siblings:adjoins-item {{
    border-right: 1px solid {COLOR_BORDER_ACCENT};
    border-bottom: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 0 0 0 4px;
    margin-right: 8px;
}}

QTreeView::branch:has-children:!has-siblings:closed,
QTreeView::branch:closed:has-children:has-siblings,
QTreeWidget::branch:has-children:!has-siblings:closed,
QTreeWidget::branch:closed:has-children:has-siblings {{
    border-image: none;
    background: transparent;
}}

QTreeView::branch:open:has-children:!has-siblings,
QTreeView::branch:open:has-children:has-siblings,
QTreeWidget::branch:open:has-children:!has-siblings,
QTreeWidget::branch:open:has-children:has-siblings  {{
    border-image: none;
    background: transparent;
}}

QTreeView::branch:selected,
QTreeWidget::branch:selected {{
    background-color: transparent;
}}

QTreeView::branch:selected:!has-children:!has-siblings:adjoins-item,
QTreeView::branch:selected:has-siblings:!adjoins-item,
QTreeView::branch:selected:has-siblings:adjoins-item,
QTreeWidget::branch:selected:!has-children:!has-siblings:adjoins-item,
QTreeWidget::branch:selected:has-siblings:!adjoins-item,
QTreeWidget::branch:selected:has-siblings:adjoins-item {{
    background: transparent;
}}

/* ComboBox */
QComboBox {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 4px;
}}
QComboBox::drop-down {{ border: none; width: 0px; }}
QComboBox QAbstractItemView {{
    background-color: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    outline: none;
    selection-background-color: transparent;
    selection-color: {COLOR_TEXT_BRIGHT};
}}
QComboBox QAbstractItemView::item {{ padding: 4px 6px; }}
QComboBox QAbstractItemView::item:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
}}
QComboBox QAbstractItemView::item:selected {{
    background-color: transparent;
    color: {COLOR_TEXT_BRIGHT};
    border-left: 2px solid {COLOR_ACCENT};
    padding-left: 4px;
}}
QComboBox QAbstractItemView::item:selected:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
    border-left: 2px solid {COLOR_ACCENT};
    padding-left: 4px;
}}

/* Buttons (generic base) */
QPushButton {{
    color: {COLOR_TEXT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 13px;
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}

/* Tab close button (override generic QPushButton) - 严格参考 Body Slider ui_constants.py */
/* 仅颜色变化，无背景/边框效果 */
QPushButton#tab_close_btn {{
    background: transparent;
    border: none;
    color: {COLOR_TEXT_DIM};
    font-size: 14px;
    font-weight: bold;
    padding: 0px;
}}
QPushButton#tab_close_btn:hover {{
    color: {COLOR_ACCENT_HOT};
}}

/* Specific button roles via objectName (global) */
{BTN_PRIMARY_STYLE}
{BTN_PRIMARY_GREEN_STYLE}
{BTN_SECONDARY_STYLE}
{BTN_DIALOG_PRIMARY_STYLE}
{BTN_DIALOG_SECONDARY_STYLE}
{BTN_DELETE_STYLE}
{BTN_RESET_STYLE}

/* Specific button roles inside card groups */
QGroupBox#section_card_group QPushButton#btn_base_primary_green {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: #543322;
    font-size: 14px;
    height: 36px;
    min-height: 36px;
}}
QGroupBox#section_card_group QPushButton#btn_base_primary_green:hover {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QGroupBox#section_card_group QPushButton#btn_base_primary_green:pressed {{
    background-color: {COLOR_BG_PRESS};
}}

QGroupBox#section_card_group QPushButton#btn_base_secondary {{
    color: {COLOR_TEXT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 12px;
    height: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QGroupBox#section_card_group QPushButton#btn_base_secondary:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QGroupBox#section_card_group QPushButton#btn_base_secondary:pressed {{
    background-color: {COLOR_BG_PRESS};
}}

/* DialogButtonBox */
QDialogButtonBox QPushButton {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT};
    padding: 4px 12px;
}}
QDialogButtonBox QPushButton:hover {{
    background-color: {COLOR_BG_HOVER_SOFT};
    border-color: {COLOR_ACCENT};
}}

/* SpinBox */
QDoubleSpinBox {{
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    background: {COLOR_BG_INPUT};
    color: {COLOR_TEXT};
    padding: 0 4px;
    height: 28px;
}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; }}

/* Slider */
QSlider::groove:horizontal {{
    background: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    height: 6px;
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {COLOR_ACCENT};
    border: 3px solid {COLOR_TEXT_BRIGHT};
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}}
QSlider::handle:horizontal:hover {{ background: {COLOR_ACCENT_HOT}; }}

/* ScrollBar vertical */
QScrollBar:vertical {{
    background: {COLOR_BG_INPUT};
    width: 8px;
    border-radius: 4px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-height: 20px;
}}
QScrollBar::handle:vertical:hover {{ background: {COLOR_ACCENT}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

/* ScrollBar horizontal */
QScrollBar:horizontal {{
    background: {COLOR_BG_INPUT};
    height: 8px;
    border-radius: 4px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-width: 20px;
}}
QScrollBar::handle:horizontal:hover {{ background: {COLOR_ACCENT}; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}

/* CheckBox - no outer border; only indicator styled */
QCheckBox {{
    color: {COLOR_TEXT};
    spacing: 6px;
    font-size: 12px;
    border: none;
    background: transparent;
    outline: none;
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_INPUT};
}}
QCheckBox::indicator:hover {{
    border-color: {COLOR_ACCENT};
    background-color: {COLOR_BG_HOVER};
}}
QCheckBox::indicator:checked {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QCheckBox::indicator:checked:hover {{
    background-color: {COLOR_ACCENT_HOT};
    border-color: {COLOR_ACCENT_HOT};
}}
/* CheckBox inside TreeWidget: keep indicator style consistent even when item is selected */
QTreeWidget QCheckBox {{
    color: {COLOR_TEXT};
    spacing: 6px;
    font-size: 12px;
    border: none;
    background: transparent;
    outline: none;
}}
QTreeWidget QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_INPUT};
}}
QTreeWidget QCheckBox::indicator:hover {{
    border-color: {COLOR_ACCENT};
    background-color: {COLOR_BG_HOVER};
}}
QTreeWidget QCheckBox::indicator:checked {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QTreeWidget QCheckBox::indicator:checked:hover {{
    background-color: {COLOR_ACCENT_HOT};
    border-color: {COLOR_ACCENT_HOT};
}}

/* Disabled CheckBox */
QCheckBox:disabled {{
    color: {COLOR_TEXT_MUTED};
}}
QCheckBox:disabled::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER};
    background-color: {COLOR_BG_SURFACE};
}}

/* Nested card-style GroupBox (e.g., SDF Mode inside Parameters) */
QGroupBox#section_card_group QGroupBox#nested_card_group {{
    font-weight: bold;
    font-size: 12px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-radius: 5px;
    margin-top: 6px;
    padding-top: 10px;
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
}}
QGroupBox#section_card_group QGroupBox#nested_card_group::title {{
    subcontrol-origin: margin;
    left: 8px;
    color: {COLOR_TEXT_BRIGHT};
}}

/* Disabled controls inside SDF Mode nested group */
QGroupBox#section_card_group QGroupBox#nested_card_group QLabel:disabled {{
    color: {COLOR_TEXT_MUTED};
}}
QGroupBox#section_card_group QGroupBox#nested_card_group QLineEdit:disabled,
QGroupBox#section_card_group QGroupBox#nested_card_group QDoubleSpinBox:disabled,
QGroupBox#section_card_group QGroupBox#nested_card_group QSpinBox:disabled {{
    color: {COLOR_TEXT_MUTED};
    border-color: {COLOR_BORDER};
    background: {COLOR_BG_INPUT};
}}
QGroupBox#section_card_group QGroupBox#nested_card_group QCheckBox:disabled {{
    color: {COLOR_TEXT_MUTED};
}}
QGroupBox#section_card_group QGroupBox#nested_card_group QPushButton:disabled,
QGroupBox#section_card_group QGroupBox#nested_card_group QPushButton#btn_base_secondary:disabled {{
    color: {COLOR_TEXT_MUTED};
    background-color: {COLOR_BG_SURFACE};
    border-color: {COLOR_BORDER};
}}

/* Selection - only apply to text editors, NOT globally (QTreeWidget needs transparent) */
QLineEdit, QTextEdit, QTextBrowser {{
    selection-background-color: {COLOR_ACCENT};
    selection-color: {COLOR_TEXT_BRIGHT};
}}

/* QTreeWidget: ensure no selection background color, and checkbox consistent */
QTreeWidget {{
    selection-background-color: transparent;
}}
QTreeWidget QCheckBox {{
    color: {COLOR_TEXT};
    spacing: 6px;
    font-size: 12px;
    border: none;
    background: transparent;
    outline: none;
}}
QTreeWidget QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_INPUT};
}}
QTreeWidget QCheckBox::indicator:hover {{
    border-color: {COLOR_ACCENT};
    background-color: {COLOR_BG_HOVER};
}}
QTreeWidget QCheckBox::indicator:checked {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QTreeWidget QCheckBox::indicator:checked:hover {{
    background-color: {COLOR_ACCENT_HOT};
    border-color: {COLOR_ACCENT_HOT};
}}

/* ============================================================ */
/* Character Pack Load Dialog styles (参考 Body Slider QSS)     */
/* ============================================================ */

QWidget#PackDialogTitleBar {{
    background-color: {COLOR_ACCENT};
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}

QLabel#PackDialogTitleLabel {{
    color: {COLOR_TEXT_WHITE};
    font-size: 13px;
    font-weight: bold;
    padding: 0px;
    background: transparent;
    background-color: transparent;
}}

QPushButton#PackDialogCloseButton {{
    background: transparent;
    border: none;
    color: {COLOR_TEXT_WHITE};
    font-size: 12px;
    font-weight: bold;
}}
QPushButton#PackDialogCloseButton:hover {{
    background-color: {COLOR_CLOSE_HOVER};
    border-radius: 3px;
}}

QLabel#PackDialogInfoLabel {{
    color: {COLOR_TEXT};
    font-size: 12px;
}}

QScrollArea#PackDialogScrollArea {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
}}
QScrollArea#PackDialogScrollArea QScrollBar:vertical {{
    background: {COLOR_BG_INPUT};
    width: 8px;
    border-radius: 4px;
    border: none;
}}
QScrollArea#PackDialogScrollArea QScrollBar::handle:vertical {{
    background: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-height: 16px;
}}
QScrollArea#PackDialogScrollArea QScrollBar::handle:vertical:hover {{
    background: {COLOR_ACCENT};
}}

QPushButton#PackDialogExportButton {{
    background-color: {COLOR_ACCENT};
    color: {COLOR_TEXT_WHITE};
    border: none;
    border-radius: 4px;
    font-size: 12px;
    font-weight: bold;
    padding: 0 8px;
}}
QPushButton#PackDialogExportButton:hover {{
    background-color: {COLOR_ACCENT_LIGHT};
}}
QPushButton#PackDialogExportButton:disabled {{
    background-color: {COLOR_BORDER};
    color: {COLOR_TEXT_DIM};
}}

QPushButton#PackDialogCancelButton {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 12px;
    padding: 0 8px;
}}
QPushButton#PackDialogCancelButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
"""

# ==========================================
# 10. BatchProgressDialog 样式（参考 LoadingOverlay）
# ==========================================

BATCH_PROGRESS_BG_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_SURFACE};
    border-bottom-left-radius: 8px;
    border-bottom-right-radius: 8px;
    border: 1px solid {COLOR_BORDER_ACCENT};
}}
"""

BATCH_PROGRESS_TITLE_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 14px;
    font-weight: bold;
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
}}
"""

BATCH_PROGRESS_INFO_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT};
    font-size: 12px;
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
}}
"""

BATCH_PROGRESS_COUNT_STYLE = f"""
QLabel {{
    color: {COLOR_ACCENT_FOCUS};
    font-size: 13px;
    font-weight: bold;
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
}}
"""

BATCH_PROGRESS_OK_STYLE = f"""
QPushButton#btn_dialog_primary {{
    color: {COLOR_TEXT_BRIGHT};
    font-weight: bold;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_ELEVATED};
    font-size: 13px;
}}
QPushButton#btn_dialog_primary:hover {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_dialog_primary:disabled {{
    color: {COLOR_TEXT_MUTED};
    background-color: {COLOR_BG_SURFACE};
    border-color: {COLOR_BORDER};
}}
"""

BATCH_PROGRESS_CANCEL_STYLE = f"""
QPushButton#btn_dialog_cancel {{
    color: {COLOR_TEXT};
    font-weight: normal;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 13px;
}}
QPushButton#btn_dialog_cancel:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_dialog_cancel:disabled {{
    color: {COLOR_TEXT_MUTED};
    background-color: {COLOR_BG_SURFACE};
    border-color: {COLOR_BORDER};
}}
"""

BATCH_PROGRESS_OPEN_FOLDER_STYLE = f"""
QPushButton#btn_dialog_open_folder {{
    color: {COLOR_TEXT};
    font-weight: normal;
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 10px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 13px;
}}
QPushButton#btn_dialog_open_folder:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_dialog_open_folder:disabled {{
    color: {COLOR_TEXT_MUTED};
    background-color: {COLOR_BG_SURFACE};
    border-color: {COLOR_BORDER};
}}
"""

BATCH_PROGRESS_BAR_STYLE = f"""
QProgressBar {{
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_ELEVATED};
    color: {COLOR_TEXT_BRIGHT};
    font-size: 11px;
    text-align: center;
}}
QProgressBar::chunk {{
    border-radius: 4px;
    background-color: {COLOR_ACCENT};
}}
"""

# ==========================================
# 11. CharacterPackLoadDialog styles
# ==========================================

CHAR_PACK_DIALOG_TITLE_BAR_STYLE = f"""
QWidget#CharPackTitleBar {{
    background-color: {COLOR_ACCENT};
    border: none;
}}
"""

CHAR_PACK_DIALOG_TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_WHITE};
    font-size: 13px;
    font-weight: bold;
    padding: 0px;
}}
"""

CHAR_PACK_DIALOG_CLOSE_BUTTON_STYLE = f"""
QPushButton {{
    background-color: transparent;
    color: {COLOR_TEXT_WHITE};
    border: none;
    font-size: 12px;
    padding: 0px;
}}
QPushButton:hover {{
    background-color: rgba(255,255,255,0.15);
    border-radius: 4px;
}}
"""

CHAR_PACK_DIALOG_CONTENT_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_PANEL};
    border: 1px solid {COLOR_BORDER};
    border-radius: 6px;
}}
"""

CHAR_PACK_DIALOG_INFO_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT};
    font-size: 12px;
}}
"""

CHAR_PACK_DIALOG_SCROLL_STYLE = f"""
QScrollArea {{
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    background-color: {COLOR_BG_INPUT};
}}
QScrollBar:vertical {{
    background: {COLOR_BG_INPUT};
    width: 8px;
    border-radius: 4px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-height: 16px;
}}
QScrollBar::handle:vertical:hover {{
    background: {COLOR_ACCENT};
}}
QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0px;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
}}
"""

CHAR_PACK_DIALOG_CHECKBOX_STYLE = f"""
QCheckBox {{
    color: {COLOR_TEXT};
    font-size: 12px;
    padding-left: 4px;
    spacing: 6px;
    border: none;
    background: transparent;
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border-radius: 3px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    background-color: {COLOR_BG_INPUT};
}}
QCheckBox::indicator:hover {{
    border-color: {COLOR_ACCENT};
    background-color: {COLOR_BG_HOVER};
}}
QCheckBox::indicator:checked {{
    background-color: {COLOR_ACCENT};
    border-color: {COLOR_ACCENT};
}}
QCheckBox::indicator:checked:hover {{
    background-color: {COLOR_ACCENT_HOT};
    border-color: {COLOR_ACCENT_HOT};
}}
"""

CHAR_PACK_DIALOG_OK_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_ACCENT};
    color: {COLOR_TEXT_WHITE};
    border: none;
    border-radius: 4px;
    font-size: 12px;
    font-weight: bold;
    padding: 4px 10px;
}}
QPushButton:hover {{
    background-color: {COLOR_ACCENT_LIGHT};
}}
QPushButton:disabled {{
    background-color: {COLOR_BORDER};
    color: {COLOR_TEXT_MUTED};
}}
"""

CHAR_PACK_DIALOG_CANCEL_BUTTON_STYLE = f"""
QPushButton {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    font-size: 12px;
    padding: 4px 10px;
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
"""

CHAR_PACK_DIALOG_SMALL_BUTTON_STYLE = f"""
QPushButton {{
    background-color: transparent;
    color: {COLOR_TEXT_DIM};
    border: 1px solid {COLOR_BORDER};
    border-radius: 3px;
    font-size: 10px;
    padding: 2px 6px;
}}
QPushButton:hover {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT};
    border-color: {COLOR_ACCENT};
}}
"""

# ==========================================
# 角色标签栏样式（参考 Body Slider 的 ui_constants.py）
# ==========================================

# -- Tab bar container --

CHAR_TAB_BAR_STYLE = f"""
QWidget#CharTabBar {{
    background-color: {COLOR_BG_MAIN};
    border: none;
}}
"""

# -- Tab scroll area (horizontal scrollbar) --

CHAR_TAB_SCROLL_STYLE = f"""
QScrollArea {{ background: transparent; border: none; }}
QScrollArea QWidget {{ background: transparent; }}
QScrollBar:horizontal {{
    height: 8px;
    background: {COLOR_BG_INPUT};
    border: none;
    border-radius: 4px;
    margin: 0px;
    spacing: 0px;
}}
QScrollBar::handle:horizontal {{
    background: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-width: 16px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {COLOR_ACCENT};
}}
QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: none;
}}
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal {{
    background: none;
}}
"""

# -- Tab container styles (参考 Body Slider) --

TAB_INACTIVE_CONTAINER_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_DIM};
    border: 1px solid {COLOR_BORDER};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}
"""

TAB_INACTIVE_HOVER_CONTAINER_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_HOVER};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_ACCENT};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}
"""

TAB_ACTIVE_CONTAINER_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_PANEL};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER_ACCENT};
    border-bottom: 2px solid {COLOR_BG_PANEL};
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}
"""

# -- Tab label styles --

TAB_INACTIVE_LABEL_STYLE = f"""
QLabel {{
    font-size: 14px;
    background: transparent;
    border: none;
    padding: 4px 8px;
    margin: 0px;
    color: {COLOR_TEXT_DIM};
}}
"""

TAB_INACTIVE_HOVER_LABEL_STYLE = f"""
QLabel {{
    font-size: 14px;
    background: transparent;
    border: none;
    padding: 4px 8px;
    margin: 0px;
    color: {COLOR_TEXT_BRIGHT};
}}
"""

TAB_ACTIVE_LABEL_STYLE = f"""
QLabel {{
    font-size: 14px;
    font-weight: bold;
    background: transparent;
    border: none;
    padding: 4px 8px;
    margin: 0px;
    color: {COLOR_TEXT_BRIGHT};
}}
"""

# -- Delete button in tab --
# 严格参考 Body Slider 的 ui_constants.py 中 TAB_DELETE_BUTTON_STYLE
# 仅颜色变化，无背景/边框效果

TAB_DELETE_BUTTON_STYLE = f"""
    QPushButton {{
        background: transparent;
        border: none;
        color: {COLOR_TEXT_DIM};
        font-family: "{FONT_FAMILY}";
        font-size: 14px;
        font-weight: bold;
    }}
    QPushButton:hover {{
        color: {COLOR_ACCENT_HOT};
    }}
"""

# -- Tab action buttons (+ and sort) --

CHAR_TAB_ACTION_BUTTON_STYLE = f"""
QPushButton#btn_base_secondary {{
    color: {COLOR_TEXT};
    border-radius: 4px;
    border: 1px solid {COLOR_BORDER_ACCENT};
    padding: 0 8px;
    background-color: {COLOR_BG_SURFACE};
    font-size: 12px;
    height: 28px;
    min-height: 28px;
    max-height: 28px;
}}
QPushButton#btn_base_secondary:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_base_secondary:pressed {{
    background-color: {COLOR_BG_PRESS};
}}
"""

# -- Sort dialog styles --

SORT_DIALOG_TITLE_BAR_STYLE = f"""
QWidget#customTitleBar {{
    background-color: {COLOR_ACCENT};
    border: none;
}}
"""

SORT_DIALOG_TITLE_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 13px;
    font-weight: bold;
    background: transparent;
    border: none;
    padding: 0 8px;
}}
"""

SORT_DIALOG_CLOSE_BUTTON_STYLE = f"""
QPushButton {{
    background-color: transparent;
    color: {COLOR_TEXT_DIM};
    border: none;
    font-size: 12px;
    font-weight: bold;
}}
QPushButton:hover {{
    background-color: {COLOR_CLOSE_HOT};
    color: white;
}}
QPushButton:pressed {{
    background-color: {COLOR_CLOSE_HOVER};
}}
"""

SORT_DIALOG_CONTENT_WIDGET_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_PANEL};
}}
"""

SORT_DIALOG_HINT_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_MUTED};
    font-size: 12px;
    padding: 0;
    margin: 0;
    background: transparent;
    border: none;
}}
"""

SORT_DIALOG_SCROLL_STYLE = f"""
QScrollArea {{
    background: {COLOR_BG_INPUT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
}}
QScrollBar:vertical {{
    background: {COLOR_BG_INPUT};
    width: 8px;
    border-radius: 4px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {COLOR_BORDER_ACCENT};
    border-radius: 4px;
    min-height: 16px;
}}
QScrollBar::handle:vertical:hover {{
    background: {COLOR_ACCENT};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
}}
"""

SORT_DIALOG_ROW_STYLE = f"""
QWidget {{
    background-color: {COLOR_BG_PANEL};
    border-bottom: 1px solid {COLOR_BORDER};
}}
"""

SORT_DIALOG_NAME_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_BRIGHT};
    font-size: 13px;
    font-weight: bold;
    background: transparent;
    border: none;
}}
"""

SORT_DIALOG_ID_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_DIM};
    font-size: 12px;
    background: transparent;
    border: none;
}}
"""

SORT_DIALOG_BUTTON_STYLE = f"""
QPushButton#btn_base_secondary {{
    background-color: {COLOR_BG_SURFACE};
    color: {COLOR_TEXT_BRIGHT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 4px;
    padding: 4px 12px;
    font-size: 12px;
}}
QPushButton#btn_base_secondary:hover {{
    background-color: {COLOR_BG_HOVER};
    border-color: {COLOR_ACCENT};
}}
QPushButton#btn_base_secondary:pressed {{
    background-color: {COLOR_BG_MAIN};
}}
"""

# Legacy aliases (keep for compatibility)
CHAR_SORT_DIALOG_ROW_STYLE = SORT_DIALOG_ROW_STYLE
CHAR_SORT_DIALOG_NAME_LABEL_STYLE = SORT_DIALOG_NAME_LABEL_STYLE
CHAR_SORT_DIALOG_ID_LABEL_STYLE = SORT_DIALOG_ID_LABEL_STYLE

# -- No-character hint label --

CHAR_TAB_NO_CHAR_LABEL_STYLE = f"""
QLabel {{
    color: {COLOR_TEXT_MUTED};
    font-size: 12px;
    font-style: italic;
    background: transparent;
    border: none;
    padding: 6px 12px;
}}
"""

# ==========================================
# 字符包加载对话框 - 标签样式
# ==========================================

# "already exists" 标签 - 严格参考 Body Slider ui_constants.py 的 pack_load_existing 标签样式
# color: COLOR_ACCENT_HOT; background: rgba(240,123,97,0.12); border: 1px solid rgba(240,123,97,0.3);
CHAR_PACK_TAG_EXISTS_STYLE = f"""
QLabel {{
    color: {COLOR_ACCENT_HOT};
    font-size: 11px;
    font-weight: bold;
    background: rgba(240,123,97,0.12);
    padding: 2px 6px;
    border-radius: 3px;
    border: 1px solid rgba(240,123,97,0.3);
}}
"""

# "\U0001f455 Outfit" 标签 - 严格参考 Body Slider ui_constants.py 的 outfit 标签样式
# color: COLOR_ACCENT_LIGHT; background: rgba(217,138,79,0.12); border: 1px solid rgba(217,138,79,0.3);
CHAR_PACK_TAG_OUTFIT_STYLE = f"""
QLabel {{
    color: {COLOR_ACCENT_LIGHT};
    font-size: 11px;
    font-weight: bold;
    background: rgba(217,138,79,0.12);
    padding: 2px 6px;
    border-radius: 3px;
    border: 1px solid rgba(217,138,79,0.3);
}}
"""
