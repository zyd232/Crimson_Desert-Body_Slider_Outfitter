"""
Body Slider Outfitter - Export Pack Worker

Runs character pack export in a background QThread.
Communicates with the main thread via PyQt signals:

- progress(current: int, stage: str)  - progress update
- finished_ok(zip_path: str)           - success
- finished_error(message: str)         - failure

stages:
- "converting"
- "compressing"
- "finalizing"

Usage:
    worker = ExportPackWorker(character_id, resource_dir, max_workers, output_zip_path)
    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.progress.connect(on_progress)
    worker.finished_ok.connect(on_ok)
    worker.finished_error.connect(on_error)
    thread.start()
"""

from PyQt6.QtCore import QObject, pyqtSignal

from core.character_pack_importer import (
    export_character_and_outfits_pack,
    CharacterPackError,
)


class ExportPackWorker(QObject):
    progress = pyqtSignal(int, str)      # current, stage
    finished_ok = pyqtSignal(str)        # zip_path
    finished_error = pyqtSignal(str)     # error message

    def __init__(self, character_id: str, resource_dir: str, max_workers: int, output_zip_path: str):
        super().__init__()
        self.character_id = character_id
        self.resource_dir = resource_dir
        self.max_workers = max_workers
        self.output_zip_path = output_zip_path

    def run(self):
        def stage_from_current(current: int) -> str:
            if current < 60:
                return "converting"
            elif current < 95:
                return "compressing"
            else:
                return "finalizing"

        def progress_callback(current: int, total: int):
            s = stage_from_current(current)
            self.progress.emit(current, s)

        try:
            zip_path = export_character_and_outfits_pack(
                character_id=self.character_id,
                resource_dir=self.resource_dir,
                max_workers=self.max_workers,
                progress_callback=progress_callback,
                output_zip_path=self.output_zip_path,
            )
            self.finished_ok.emit(zip_path)
        except CharacterPackError as e:
            self.finished_error.emit(str(e))
        except Exception as e:
            self.finished_error.emit(f"Export failed: {e}")