"""The file panel: folders and pictures, newest first."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QStyle

THUMBNAIL = QSize(128, 80)
STYLE = """
QListWidget {
    background: #2e2108; color: #f4efe2; border: none; border-radius: 24px;
    padding: 12px; font-size: 16px; outline: none;
}
QListWidget::item { padding: 6px; border-radius: 10px; }
QListWidget::item:hover { background: rgba(255, 255, 255, 25); }
QListWidget::item:selected { background: rgba(255, 255, 255, 55); color: #f4efe2; }
"""


def image_suffixes() -> set[str]:
    return {f".{bytes(name).decode()}" for name in QImageReader.supportedImageFormats()}


def load_image(path: Path) -> QImage:
    """A null image if the file cannot be read. Photos are turned upright."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    return reader.read()


def list_folder(folder: Path) -> list[Path]:
    """Subfolders by name, then pictures, newest first. Hidden files are left out."""
    suffixes = image_suffixes()
    folders, pictures = [], []
    for path in folder.iterdir():
        if path.name.startswith("."):
            continue
        try:
            if path.is_dir():
                folders.append(path)
            elif path.suffix.lower() in suffixes:
                pictures.append((path.stat().st_mtime, path))
        except OSError:
            continue  # vanished, or a broken link
    folders.sort(key=lambda path: path.name.lower())
    pictures.sort(reverse=True)
    return folders + [path for _, path in pictures]


class Browser(QListWidget):
    picked = Signal(object)  # the Path of a picture, or None for the screenshot
    failed = Signal(str)

    def __init__(self, parent, folder: Path):
        super().__init__(parent)
        self.folder = folder if folder.is_dir() else Path.home()
        self.has_capture = False  # offer the way back to the first picture
        self._pending: list[QListWidgetItem] = []  # still without a thumbnail
        self._loader = QTimer(self, interval=0)
        self._loader.timeout.connect(self._load_thumbnail)
        self.setIconSize(THUMBNAIL)
        self.setStyleSheet(STYLE)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        # The editor keeps the keyboard and passes the keys on.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.itemClicked.connect(self.choose)
        self.hide()

    def open_folder(self, folder: Path) -> None:
        try:
            paths = list_folder(folder)
        except OSError as error:
            self.failed.emit(f"Cannot open folder: {error.strerror}")
            return
        came_from, self.folder = self.folder, folder
        self._pending.clear()
        self.clear()
        if self.has_capture:
            self._add("Back to screenshot", None, QStyle.StandardPixmap.SP_ArrowBack)
        if folder.parent != folder:
            self._add(".. (up)", folder.parent, QStyle.StandardPixmap.SP_FileDialogToParent)
        for path in paths:
            if path.is_dir():
                self._add(path.name, path, QStyle.StandardPixmap.SP_DirIcon)
            else:
                self._pending.append(self._add(path.name, path))
        rows = [self.item(row) for row in range(self.count())]
        self.setCurrentItem(
            next((i for i in rows if i.data(Qt.ItemDataRole.UserRole) == came_from), rows[0])
            if rows else None
        )
        self._loader.start()

    def _add(self, name: str, path: Path | None, icon=None) -> QListWidgetItem:
        item = QListWidgetItem(name, self)
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setSizeHint(QSize(0, THUMBNAIL.height() + 16))
        if icon is not None:
            item.setIcon(self.style().standardIcon(icon))
        else:
            blank = QPixmap(THUMBNAIL)
            blank.fill(Qt.GlobalColor.transparent)
            item.setIcon(QIcon(blank))
        return item

    def _load_thumbnail(self) -> None:
        """One per turn of the event loop, so a big folder does not freeze."""
        if not self._pending:
            self._loader.stop()
            return
        item = self._pending.pop(0)
        reader = QImageReader(str(item.data(Qt.ItemDataRole.UserRole)))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.width() > THUMBNAIL.width() or size.height() > THUMBNAIL.height():
            reader.setScaledSize(
                size.scaled(THUMBNAIL, Qt.AspectRatioMode.KeepAspectRatio)
            )
        image = reader.read()
        if not image.isNull():
            item.setIcon(QIcon(QPixmap.fromImage(image)))

    def choose(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path is not None and path.is_dir():
            self.open_folder(path)
        else:
            self.picked.emit(path)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.currentItem():
                self.choose(self.currentItem())
        elif key == Qt.Key.Key_Backspace:
            self.open_folder(self.folder.parent)
        else:
            super().keyPressEvent(event)
