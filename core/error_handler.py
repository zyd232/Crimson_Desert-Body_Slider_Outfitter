"""
Error report collector for Body Slider Outfitter.
Captures application errors and unexpected crashes, writes logs to error_report/ directory.
"""

import sys
import os
import time
import platform
import traceback
from typing import Optional

from .version import get_version


def get_error_report_dir(root_dir: str) -> str:
    """Get or create the error_report directory."""
    error_dir = os.path.join(root_dir, "error_report")
    os.makedirs(error_dir, exist_ok=True)
    return error_dir


def _build_system_info(app_version: str) -> str:
    lines = []
    lines.append("=" * 60)
    lines.append("SYSTEM INFORMATION")
    lines.append("=" * 60)
    lines.append(f"App Name:    Body Slider Outfitter")
    lines.append(f"App Version: {app_version}")
    lines.append(f"OS:          {platform.system()} {platform.release()} {platform.version()}")
    lines.append(f"Arch:        {platform.machine()}")
    lines.append(f"Python:      {platform.python_version()}")
    lines.append(f"Exec:        {sys.executable}")
    lines.append(f"Frozen:      {getattr(sys, 'frozen', False)}")
    if getattr(sys, "frozen", False):
        lines.append(f"Executable: {sys.argv[0]}")
    lines.append(f"Working Dir: {os.getcwd()}")
    lines.append("")
    return "\n".join(lines)


def write_error_report(
    root_dir: str,
    error_message: str,
    exc_info=None,
    prefix: str = "error",
) -> str:
    """
    Utility to write an error report log file from within try/except.
    Returns path to the log file.
    """
    error_dir = get_error_report_dir(root_dir)
    app_version = get_version()

    tb = ""
    try:
        if exc_info:
            tb = "".join(traceback.format_exception(*exc_info))
        else:
            tb = "".join(traceback.format_exception(*sys.exc_info()))
    except Exception:
        tb = "(traceback unavailable)"

    log_lines = []
    log_lines.append("=" * 60)
    log_lines.append("ERROR REPORT")
    log_lines.append("=" * 60)
    log_lines.append(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}")
    log_lines.append(f"Message: {error_message}")
    log_lines.append("")
    log_lines.append("-" * 60)
    log_lines.append("TRACEBACK")
    log_lines.append("-" * 60)
    log_lines.append(tb)
    log_lines.append("")
    log_lines.append(_build_system_info(app_version))

    full_log = "\n".join(log_lines)

    ts = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    filename = f"{prefix}_{ts}.log"
    filepath = os.path.join(error_dir, filename)

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(full_log)
    except Exception:
        try:
            with open("error.log", "a", encoding="utf-8") as f:
                f.write(full_log + "\n")
            return "error.log"
        except Exception:
            return ""

    return filepath


def write_outfit_failure_report(
    root_dir: str,
    failures,
    prefix: str = "batch_failures",
) -> str:
    """
    Write a single report file listing every outfit skipped in a batch.

    `failures` is a list of dicts with keys "outfit", "error" and optionally
    "path" / "traceback" (see core.orchestrator._format_outfit_failure).

    Returns the log file path, or "" when there is nothing to report / on
    write failure.
    """
    if not failures:
        return ""

    error_dir = get_error_report_dir(root_dir)
    app_version = get_version()

    log_lines = []
    log_lines.append("=" * 60)
    log_lines.append("OUTFIT FAILURE REPORT")
    log_lines.append("=" * 60)
    log_lines.append(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}")
    log_lines.append(f"Failed outfits: {len(failures)}")
    log_lines.append("")
    log_lines.append("-" * 60)
    log_lines.append("SUMMARY")
    log_lines.append("-" * 60)
    for i, item in enumerate(failures, 1):
        log_lines.append(f"{i}. {item.get('outfit', '?')}")
        log_lines.append(f"   {item.get('error', '')}")

    for i, item in enumerate(failures, 1):
        log_lines.append("")
        log_lines.append("-" * 60)
        log_lines.append(f"[{i}] {item.get('outfit', '?')}")
        if item.get("path"):
            log_lines.append(f"Path:  {item['path']}")
        log_lines.append(f"Error: {item.get('error', '')}")
        log_lines.append("")
        log_lines.append(item.get("traceback") or "(traceback unavailable)")

    log_lines.append("")
    log_lines.append(_build_system_info(app_version))

    full_log = "\n".join(log_lines)

    ts = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    filepath = os.path.join(error_dir, f"{prefix}_{ts}.log")

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(full_log)
        return filepath
    except Exception:
        return ""


def show_error_dialog(
    parent,
    root_dir: str,
    T,
    title_key: str = "error.generic_title",
    message_key: str = "error.generic_message",
    exc_info=None,
    error_message: Optional[str] = None,
    prefix: str = "error",
):
    """
    Centralized error dialog:
    - Writes an error report log.
    - Shows a clean QMessageBox that tells the user to check the log file
      instead of dumping raw traceback into the dialog.

    T must be a TranslationProxy (or compatible object with __getitem__).
    """
    from PyQt6.QtWidgets import QMessageBox

    log_path = write_error_report(
        root_dir=root_dir,
        error_message=error_message or "An error occurred.",
        exc_info=exc_info,
        prefix=prefix,
    )

    title = T[title_key]
    message = T[message_key]
    log_hint = T.get(
        "error.log_hint",
        "An error report has been saved. Please check the log file for details.",
    )
    log_path_label = T.get("error.log_path", "Log file:")

    msg = QMessageBox(parent)
    msg.setIcon(QMessageBox.Icon.Critical)
    msg.setWindowTitle(title)
    msg.setText(message)

    informative_parts = [log_hint]
    if log_path:
        informative_parts.append(f"{log_path_label} {log_path}")
    msg.setInformativeText("\n".join(informative_parts))

    msg.setStandardButtons(QMessageBox.StandardButton.Ok)
    msg.setDefaultButton(QMessageBox.StandardButton.Ok)
    msg.exec()

    return log_path


# ------------ Crash handling (for uncaught exceptions) ------------

def _crash_except_hook(
    root_dir: str,
    original_hook,
    exc_type,
    exc_value,
    exc_tb,
):
    """
    Custom sys.excepthook for crash logging.
    - Always writes a crash log to error_report/.
    - Then optionally shows a simple message (if safe).
    """
    # Avoid recursion
    sys.excepthook = original_hook

    # If it's a keyboard interrupt, behave normally
    if exc_type in (KeyboardInterrupt, SystemExit):
        original_hook(exc_type, exc_value, exc_tb)
        return

    app_version = get_version()

    tb_text = ""
    try:
        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    except Exception:
        tb_text = "(traceback unavailable)"

    log_lines = []
    log_lines.append("=" * 60)
    log_lines.append("CRASH REPORT")
    log_lines.append("=" * 60)
    log_lines.append(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}")
    log_lines.append(f"Exception: {exc_type.__name__}: {exc_value}")
    log_lines.append("")
    log_lines.append("-" * 60)
    log_lines.append("TRACEBACK")
    log_lines.append("-" * 60)
    log_lines.append(tb_text)
    log_lines.append("")
    log_lines.append(_build_system_info(app_version))

    full_log = "\n".join(log_lines)

    ts = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    filename = f"crash_{ts}.log"

    # Attempt to write to error_report
    written = False
    try:
        error_dir = get_error_report_dir(root_dir)
        filepath = os.path.join(error_dir, filename)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(full_log)
        written = True
    except Exception:
        pass

    # Fallback: write to current directory
    if not written:
        try:
            with open("crash.log", "a", encoding="utf-8") as f:
                f.write(full_log + "\n")
        except Exception:
            pass

    # Try to show a minimal message box if running with GUI
    try:
        from PyQt6.QtWidgets import QApplication, QMessageBox
        if QApplication.instance() is not None:
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Icon.Critical)
            msg.setWindowTitle("Unexpected Error")
            msg.setText(
                "The application encountered an unexpected error and may close.\n"
                "A crash report has been saved. Please send it to the developer."
            )
            msg.setStandardButtons(QMessageBox.StandardButton.Ok)
            msg.exec()
    except Exception:
        pass

    # Call original hook to let default handling occur
    original_hook(exc_type, exc_value, exc_tb)


def write_thread_error_report(
    root_dir: str,
    error_message: str,
    tb_text: str = "",
    prefix: str = "thread_error",
) -> str:
    """
    Write an error report from a background thread (QThread / worker).

    This function is designed to be called inside a worker thread where
    sys.exc_info() may not be reliable. The caller should pass the already
    formatted traceback string.

    Returns the path to the log file, or empty string on failure.
    """
    error_dir = get_error_report_dir(root_dir)
    app_version = get_version()

    log_lines = []
    log_lines.append("=" * 60)
    log_lines.append("THREAD ERROR REPORT")
    log_lines.append("=" * 60)
    log_lines.append(f"Time: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}")
    log_lines.append(f"Message: {error_message}")
    log_lines.append("")
    log_lines.append("-" * 60)
    log_lines.append("TRACEBACK")
    log_lines.append("-" * 60)
    log_lines.append(tb_text if tb_text else "(traceback unavailable)")
    log_lines.append("")
    log_lines.append(_build_system_info(app_version))

    full_log = "\n".join(log_lines)

    ts = time.strftime("%Y%m%d_%H%M%S", time.localtime())
    filename = f"{prefix}_{ts}.log"
    filepath = os.path.join(error_dir, filename)

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(full_log)
    except Exception:
        try:
            with open("error.log", "a", encoding="utf-8") as f:
                f.write(full_log + "\n")
            return "error.log"
        except Exception:
            return ""

    return filepath


def install_crash_handler(root_dir: str):
    """
    Install a global crash handler that logs unexpected exceptions to error_report/.
    Call this once at application startup in main.py.
    """
    original_hook = sys.excepthook
    sys.excepthook = lambda exc_type, exc_value, exc_tb: _crash_except_hook(
        root_dir, original_hook, exc_type, exc_value, exc_tb
    )


def install_threading_excepthook(root_dir: str):
    """
    Install a global threading.excepthook so that uncaught exceptions in
    standard threading.Thread are also logged to error_report/.

    Note: This does NOT cover QThread (which uses PyQt's event loop),
    but provides an extra safety net for any stdlib threads.
    """
    import threading

    def _thread_excepthook(args):
        tb_text = ""
        try:
            tb_text = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_tb))
        except Exception:
            tb_text = "(traceback unavailable)"

        error_message = f"{args.exc_type.__name__}: {args.exc_value}"
        write_thread_error_report(
            root_dir=root_dir,
            error_message=error_message,
            tb_text=tb_text,
            prefix="thread_crash",
        )

    threading.excepthook = _thread_excepthook
