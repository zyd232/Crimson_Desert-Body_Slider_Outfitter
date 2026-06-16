"""
Body Slider Outfitter - Entry point
"""

import sys
import os
import logging

# Install crash handler before any app-specific imports
from core.error_handler import install_crash_handler

# Basic logging config (stdout)
logging.basicConfig(
    level=logging.ERROR,
    format="[%(asctime)s][%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QIcon, QPalette, QColor


def main():
    # Multiprocessing support for PyInstaller-packed executables.
    # Without this, child processes created by ProcessPoolExecutor will
    # re-execute the entire program (appearing as a new window).
    multiprocessing = __import__("multiprocessing")
    multiprocessing.freeze_support()

    # Determine root directory
    if getattr(sys, "frozen", False):
        root_dir = os.path.dirname(sys.executable)
    else:
        root_dir = os.path.dirname(os.path.abspath(__file__))

    # Install global crash handler for uncaught exceptions
    install_crash_handler(root_dir)

    # Install threading.excepthook for stdlib thread crash logging
    from core.error_handler import install_threading_excepthook
    install_threading_excepthook(root_dir)

    # High-DPI settings
    os.environ.pop("QT_ENABLE_HIGHDPI_SCALING", None)

    app = QApplication(sys.argv)

    # Dark theme base
    app.setStyle("Fusion")

    # 统一高亮色为项目主题色，消除 QTreeView 等控件的默认蓝色竖线
    palette = app.palette()
    theme_highlight = QColor("#c56d43")  # COLOR_ACCENT
    palette.setColor(QPalette.ColorRole.Highlight, theme_highlight)
    # 覆盖 Qt6/Windows 的系统强调色（Accent），防止蓝色选中框/蓝线
    palette.setColor(QPalette.ColorRole.Accent, theme_highlight)
    app.setPalette(palette)

    # Optional: set application icon
    # Icon path logic similar to Body Slider Pro
    if getattr(sys, "frozen", False):
        icon_root = getattr(sys, "_MEIPASS", "")
    else:
        icon_root = root_dir

    if icon_root:
        icon_path = os.path.join(icon_root, "core", "assets", "icon.ico")
        if not os.path.exists(icon_path):
            icon_path = os.path.join(icon_root, "icon.ico")
        if os.path.exists(icon_path):
            app.setWindowIcon(QIcon(icon_path))

    from gui.main_window import OutfitterMainWindow
    window = OutfitterMainWindow()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()