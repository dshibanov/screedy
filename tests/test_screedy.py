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


@pytest.mark.parametrize("tool", [None, "pen", "highlighter", "text"])
def test_window_paints_in_every_mode(editor, tool, capfd):
    editor.tool = tool
    assert not editor.grab().isNull()
    assert "Error" not in capfd.readouterr().err


def start_text(editor):
    click(editor, "text")
    point = editor.image_rect().center().toPoint()
    QTest.mouseClick(editor, Qt.MouseButton.LeftButton, pos=point)


def test_typed_text_is_in_saved_picture(editor):
    start_text(editor)
    QTest.keyClicks(editor, "dhtx")  # letters that are also shortcuts
    QTest.keyClick(editor, Qt.Key.Key_Backspace)
    assert editor.tool == "text" and editor.typing.text == "dht"
    click(editor, "save")
    saved = QImage(str(editor.saved_path))
    assert any(
        saved.pixelColor(x, y) != QColor("white")
        for x in range(400, 460)
        for y in range(280, 320)
    )


def test_escape_while_typing_drops_only_the_text(editor):
    start_text(editor)
    QTest.keyClicks(editor, "oops")
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert editor.isVisible() and editor.document.strokes == []


def test_enter_finishes_text_and_blank_text_is_dropped(editor):
    start_text(editor)
    QTest.keyClicks(editor, "a")
    QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClicks(editor, "b")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert editor.isVisible() and editor.typing is None
    assert editor.document.strokes[0].text == "a\nb"
    start_text(editor)  # second press switches the tool off
    start_text(editor)
    editor.finish_text()
    assert len(editor.document.strokes) == 1


@pytest.fixture
def pictures(tmp_path):
    """A folder with one red picture, a subfolder and a file to ignore."""
    image = QImage(300, 200, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    image.save(str(tmp_path / "red.png"))
    (tmp_path / "sub").mkdir()
    (tmp_path / "notes.txt").write_text("x")
    return tmp_path


def pick(editor, name):
    items = editor.browser.findItems(name, Qt.MatchFlag.MatchExactly)
    rect = editor.browser.visualItemRect(items[0])
    QTest.mouseClick(
        editor.browser.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
    )


def names(editor):
    return [editor.browser.item(i).text() for i in range(editor.browser.count())]


def test_browse_open_edit_and_save_leaves_original(editor, pictures):
    original = (pictures / "red.png").read_bytes()
    click(editor, "files")
    assert names(editor) == [".. (up)", "sub", "red.png"]
    pick(editor, "red.png")
    assert not editor.browser.isVisible()
    assert editor.document.bounds == QRectF(0, 0, 300, 200)
    click(editor, "save")
    assert editor.saved_path != pictures / "red.png"
    assert (pictures / "red.png").read_bytes() == original


def test_edits_survive_switching_pictures(editor, pictures):
    capture = editor.document
    click(editor, "draw")
    center = editor.image_rect().center()
    drag(editor, center, center + QPointF(50, 0))
    click(editor, "files")
    pick(editor, "red.png")
    drag(editor, editor.image_rect().center(), editor.image_rect().center())
    opened = editor.document
    click(editor, "files")
    pick(editor, "Back to screenshot")
    assert editor.document is capture and len(capture.strokes) == 1
    click(editor, "files")
    pick(editor, "red.png")
    assert editor.document is opened and len(opened.strokes) == 1


def test_keys_in_panel_do_not_save_or_quit(editor, pictures):
    QTest.keyClick(editor, Qt.Key.Key_B)
    QTest.keyClick(editor, Qt.Key.Key_Down)  # sub
    QTest.keyClick(editor, Qt.Key.Key_Return)
    assert editor.browser.folder == pictures / "sub"
    QTest.keyClick(editor, Qt.Key.Key_Backspace)
    assert editor.browser.folder == pictures
    QTest.keyClick(editor, Qt.Key.Key_Escape)
    assert editor.isVisible() and not editor.browser.isVisible()
    assert editor.saved_path is None


def test_broken_picture_is_reported(editor, pictures):
    (pictures / "bad.png").write_text("not a png")
    document = editor.document
    click(editor, "files")
    pick(editor, "bad.png")
    assert editor.document is document and editor.message == "Cannot open bad.png"
