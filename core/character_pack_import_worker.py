"""
Body Slider Outfitter - Character Pack Import Worker

Responsibilities:
- Run character pack import (clean + extract) in a background thread.
- Emit progress signals so the UI can update a full-screen loading overlay.
- Decouple the heavy ZIP extraction from the main GUI thread.
"""

import logging
import sys
import traceback
from PyQt6.QtCore import QThread, pyqtSignal, pyqtSlot

logger = logging.getLogger(__name__)


class CharacterPackImportWorker(QThread):
    """
    Background worker for importing a character pack.

    Signals:
        progress(text: str)  - Emitted at each stage with a human-readable status text.
        finished(success: bool, original_pac_path: str, error: str)
            - Emitted when import completes.
              - success=True: original_pac_path contains the result.
              - success=False: error contains the error message.
    """

    progress = pyqtSignal(str)
    finished = pyqtSignal(bool, str, str)

    def __init__(
        self,
        zip_path: str,
        character_id: str,
        resource_dir: str,
        root_dir: str = "",
    ):
        super().__init__()
        self._zip_path = zip_path
        self._character_id = character_id
        self._resource_dir = resource_dir
        self._root_dir = root_dir
        self._running = True

    def run(self):
        try:
            self.progress.emit("cleaning_existing_data")
            from .character_pack_importer import clean_character_data
            clean_character_data(self._character_id, self._resource_dir)

            self.progress.emit("extracting_character_pack")
            from .character_pack_importer import import_character_pack
            original_pac_path = import_character_pack(
                zip_path=self._zip_path,
                character_id=self._character_id,
                resource_dir=self._resource_dir,
            )

            self.progress.emit("import_complete")
            self.finished.emit(True, original_pac_path, "")

        except Exception as e:
            logger.error("Character pack import failed: %s", e, exc_info=True)
            tb_text = "".join(traceback.format_exception(*sys.exc_info()))
            # 在后台线程中写入错误日志
            if self._root_dir:
                try:
                    from core.error_handler import write_thread_error_report
                    write_thread_error_report(
                        root_dir=self._root_dir,
                        error_message=f"CharacterPackImportWorker error: {e}",
                        tb_text=tb_text,
                        prefix="import_error",
                    )
                except Exception:
                    pass
            self.finished.emit(False, "", str(e))

    def stop(self):
        self._running = False