import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from screedy import system
from screedy.document import Document
from screedy.editor import Editor


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def editor(app, tmp_path):
    image = QImage(800, 600, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    widget = Editor(Document(image), tmp_path)
    widget.resize(1200, 900)
    widget.show()
    yield widget
    widget.close()


def click(editor, name):
    point = editor.buttons()[name].center().toPoint()
    QTest.mouseClick(editor, Qt.MouseButton.LeftButton, pos=point)


def drag(editor, start: QPointF, end: QPointF):
    button = Qt.MouseButton.LeftButton
    QTest.mousePress(editor, button, pos=start.toPoint())
    QTest.mouseMove(editor, end.toPoint())
    QTest.mouseRelease(editor, button, pos=end.toPoint())


def test_delete_writes_nothing(editor, tmp_path):
    click(editor, "delete")
    assert not editor.isVisible()
    assert list(tmp_path.iterdir()) == []


def test_save_writes_png_and_closes(editor):
    click(editor, "save")
    assert not editor.isVisible()
    saved = QImage(str(editor.saved_path))
    assert (saved.width(), saved.height()) == (800, 600)


def test_save_never_overwrites(app, tmp_path):
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(0)
    paths = {system.save_png(image, tmp_path) for _ in range(3)}
    assert len(paths) == 3


def test_failed_save_keeps_editor_open(editor, tmp_path):
    (tmp_path / "file").write_text("x")
    editor.directory = tmp_path / "file"
    click(editor, "save")
    assert editor.isVisible()
    assert editor.message.startswith("Not saved")


def test_share_copies_and_stays_open(editor, monkeypatch):
    copied = []
    monkeypatch.setattr(system, "copy_to_clipboard", copied.append)
    click(editor, "share")
    assert editor.isVisible() and len(copied) == 1


def test_drawing_and_undo(editor):
    click(editor, "draw")
    center = editor.image_rect().center()
    drag(editor, center, center + QPointF(100, 0))
    result = editor.document.render()
    assert result.pixelColor(420, 300) == QColor("#ff3b30")
    click(editor, "undo")
    assert editor.document.render().pixelColor(420, 300) == QColor("white")


def test_highlighter_keeps_dark_content_dark(editor):
    editor.document.image.fill(QColor("black"))
    click(editor, "draw")
    click(editor, "highlighter")
    center = editor.image_rect().center()
    drag(editor, center, center + QPointF(100, 0))
    assert editor.document.render().pixelColor(420, 300) == QColor("black")


def test_drag_corner_crops(editor):
    corner = editor.crop_rect().topLeft()
    drag(editor, corner, corner + QPointF(100, 50))
    result = editor.document.render()
    assert (result.width(), result.height()) == (700, 550)


def test_crop_stays_inside_image(app):
    image = QImage(200, 100, QImage.Format.Format_RGB32)
    document = Document(image)
    document.resize_crop(document.crop, "lt", 999, -999)
    assert document.crop == QRectF(184, 0, 16, 100)
    document.move_crop(document.crop, 999, 999)
    assert document.crop == QRectF(184, 0, 16, 100)


def test_escape_discards(editor, tmp_path):
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert not editor.isVisible() and list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("tool", [None, "pen", "highlighter"])
def test_window_paints_in_every_mode(editor, tool, capfd):
    editor.tool = tool
    assert not editor.grab().isNull()
    assert "Error" not in capfd.readouterr().err
