"""The full-screen editor window."""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QWidget

from screedy import system
from screedy.browser import Browser, load_image
from screedy.document import (
    HIGHLIGHTER,
    PEN,
    TEXT,
    Document,
    Stroke,
    paint_stroke,
    text_font,
    text_lines,
)

COLORS = ["#ff3b30", "#ffcc00", "#34c759", "#0a84ff", "#111111", "#ffffff"]
INK = QColor("#f4efe2")
DARK = QColor("#2e2108")
GOLD = QColor("#d9c9a3")
HANDLE_REACH = 18.0
PANEL_WIDTH = 380


class Editor(QWidget):
    def __init__(self, document: Document, directory: Path):
        super().__init__()
        self.document = document
        self.directory = directory
        self.saved_path: Path | None = None
        self.tool: str | None = None  # None means crop mode
        self.colors = {
            PEN: QColor(COLORS[0]),
            HIGHLIGHTER: QColor(COLORS[1]),
            TEXT: QColor(COLORS[0]),
        }
        self.typing: Stroke | None = None  # text still being written
        self.message = ""
        self._drag = None
        self._timer = QTimer(self, singleShot=True, interval=1600)
        self._timer.timeout.connect(lambda: self.show_message(""))
        self.setWindowTitle("screedy")
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # Pictures left for another one keep their edits until we close.
        self.capture = document  # what we started with
        self._opened: dict[Path, Document] = {}
        self.browser = Browser(self, directory)
        self.browser.picked.connect(self.open_picture)
        self.browser.failed.connect(self.show_message)

    # -- geometry -------------------------------------------------------

    def image_rect(self) -> QRectF:
        """Where the whole screenshot is shown, in widget coordinates."""
        bounds = self.document.bounds
        left = PANEL_WIDTH + 60 if self.browser.isVisible() else 60
        area = QRectF(self.rect()).adjusted(left, 130, -60, -130)
        scale = min(area.width() / bounds.width(), area.height() / bounds.height(), 1.0)
        rect = QRectF(0, 0, bounds.width() * scale, bounds.height() * scale)
        rect.moveCenter(area.center())
        return rect

    def scale(self) -> float:
        return self.image_rect().width() / self.document.bounds.width()

    def to_image(self, point: QPointF) -> QPointF:
        return (point - self.image_rect().topLeft()) / self.scale()

    def crop_rect(self) -> QRectF:
        crop, scale = self.document.crop, self.scale()
        return QRectF(
            self.image_rect().topLeft() + crop.topLeft() * scale, crop.size() * scale
        )

    def buttons(self) -> dict[str, QRectF]:
        width, height = self.width(), self.height()
        rects = {
            "delete": QRectF(32, 32, 72, 72),
            "files": QRectF(128, 32, 72, 72),
            "save": QRectF(width - 104, 32, 72, 72),
            "share": QRectF(width - 208, 32, 72, 72),
            "text": QRectF(width - 296, 32, 72, 72),
            "draw": QRectF(width - 384, 32, 72, 72),
        }
        if self.tool:
            names = [*COLORS, "undo"]
            if self.tool != TEXT:
                names = [PEN, HIGHLIGHTER, *names]
            x = width / 2 - len(names) * 52 / 2
            for index, name in enumerate(names):
                rects[name] = QRectF(x + index * 52 + 4, height - 108, 44, 44)
        return rects

    def button_at(self, point: QPointF) -> str | None:
        return next((n for n, r in self.buttons().items() if r.contains(point)), None)

    def edges_at(self, point: QPointF) -> str:
        """Which crop edges the pointer is on: "", "l", "tr", ..."""
        rect = self.crop_rect()
        reach = HANDLE_REACH
        if not rect.adjusted(-reach, -reach, reach, reach).contains(point):
            return ""
        horizontal = min(
            (abs(point.x() - rect.left()), "l"), (abs(point.x() - rect.right()), "r")
        )
        vertical = min(
            (abs(point.y() - rect.top()), "t"), (abs(point.y() - rect.bottom()), "b")
        )
        return "".join(edge for gap, edge in (horizontal, vertical) if gap <= reach)

    # -- actions --------------------------------------------------------

    def show_message(self, text: str) -> None:
        self.message = text
        if text:
            self._timer.start()
        self.update()

    def finish_text(self) -> None:
        """Keep the text being written, or drop it if it is blank."""
        if self.typing and not self.typing.text.strip():
            self.document.strokes.remove(self.typing)
        self.typing = None
        self.update()

    def toggle_browser(self) -> None:
        if self.browser.isVisible():
            self.browser.hide()
        else:
            self._refresh_browser()
            self.browser.show()
        self.update()

    def _refresh_browser(self) -> None:
        self.browser.has_capture = self.document is not self.capture
        self.browser.open_folder(self.browser.folder)

    def open_picture(self, path: Path | None) -> None:
        """Edit another file; None goes back to the picture we started with."""
        self.finish_text()
        if path is None:
            document = self.capture
        elif path in self._opened:
            document = self._opened[path]
        else:
            image = load_image(path)
            if image.isNull():
                self.show_message(f"Cannot open {path.name}")
                return
            document = self._opened[path] = Document(image)
        self.document = document
        self._drag = None
        self.browser.hide()
        self.update()

    def resizeEvent(self, event) -> None:
        self.browser.setGeometry(32, 128, PANEL_WIDTH, max(self.height() - 192, 0))

    def press(self, name: str) -> None:
        if name not in COLORS:
            self.finish_text()
        if name == "delete":
            self.close()  # nothing has been written to disk
        elif name == "files":
            self.toggle_browser()
        elif name == "save":
            try:
                self.saved_path = system.save_png(self.document.render(), self.directory)
            except (OSError, RuntimeError) as error:
                self.show_message(f"Not saved: {error}")
                return
            self.close()
        elif name == "share":
            try:
                system.copy_to_clipboard(self.document.render())
            except (OSError, RuntimeError) as error:
                self.show_message(f"Not copied: {error}")
                return
            self.show_message("Copied to clipboard")
        elif name == "draw":
            self.tool = None if self.tool in (PEN, HIGHLIGHTER) else PEN
        elif name == TEXT:
            self.tool = None if self.tool == TEXT else TEXT
        elif name in (PEN, HIGHLIGHTER):
            self.tool = name
        elif name in COLORS and self.tool:
            self.colors[self.tool] = QColor(name)
            if self.typing:
                self.typing.color = QColor(name)
        elif name == "undo":
            self.document.undo()
        self.update()

    # -- input ----------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if self.typing and self._type(event):
            return
        if key == Qt.Key.Key_B or event.matches(QKeySequence.StandardKey.Open):
            self.press("files")
        elif self.browser.isVisible():
            # Keys drive the panel, so Enter and Esc cannot save or quit here.
            if key == Qt.Key.Key_Escape:
                self.toggle_browser()
            else:
                self.browser.keyPressEvent(event)
        elif key == Qt.Key.Key_Escape:
            self.press("delete")
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or event.matches(
            QKeySequence.StandardKey.Save
        ):
            self.press("save")
        elif event.matches(QKeySequence.StandardKey.Copy):
            self.press("share")
        elif event.matches(QKeySequence.StandardKey.Undo):
            self.press("undo")
        elif key == Qt.Key.Key_D:
            self.press("draw")
        elif key == Qt.Key.Key_P:
            self.press(PEN)
        elif key == Qt.Key.Key_H:
            self.press(HIGHLIGHTER)
        elif key == Qt.Key.Key_T:
            self.press(TEXT)

    def _type(self, event) -> bool:
        """Handle a key while writing. False leaves it to the shortcuts."""
        key, text = event.key(), event.text()
        if key == Qt.Key.Key_Escape:
            self.document.strokes.remove(self.typing)
            self.typing = None
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.typing.text += "\n"
            else:
                self.finish_text()
        elif key == Qt.Key.Key_Backspace:
            self.typing.text = self.typing.text[:-1]
        elif text and text.isprintable():
            self.typing.text += text
        else:
            return False
        self.update()
        return True

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.position()
        name = self.button_at(point)
        if name:
            self.press(name)
            return
        if self.tool == TEXT:
            self.finish_text()
            if self.crop_rect().contains(point):
                self.typing = Stroke(TEXT, QColor(self.colors[TEXT]))
                self.typing.points.append(self.to_image(point))
                self.document.strokes.append(self.typing)
        elif self.tool:
            if self.crop_rect().contains(point):
                stroke = Stroke(self.tool, QColor(self.colors[self.tool]))
                stroke.points.append(self.to_image(point))
                self.document.strokes.append(stroke)
                self._drag = ("stroke", stroke)
        else:
            edges = self.edges_at(point)
            if edges or self.crop_rect().contains(point):
                self._drag = ("crop", edges, point, QRectF(self.document.crop))
        self.update()

    def mouseMoveEvent(self, event) -> None:
        point = event.position()
        if not self._drag:
            self._update_cursor(point)
        elif self._drag[0] == "stroke":
            self._drag[1].points.append(self.to_image(point))
        else:
            _, edges, origin, start = self._drag
            delta = (point - origin) / self.scale()
            if edges:
                self.document.resize_crop(start, edges, delta.x(), delta.y())
            else:
                self.document.move_crop(start, delta.x(), delta.y())
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None

    def _update_cursor(self, point: QPointF) -> None:
        shape = Qt.CursorShape.ArrowCursor
        if self.button_at(point):
            shape = Qt.CursorShape.PointingHandCursor
        elif self.tool:
            if self.crop_rect().contains(point):
                shape = (
                    Qt.CursorShape.IBeamCursor
                    if self.tool == TEXT
                    else Qt.CursorShape.CrossCursor
                )
        else:
            edges = self.edges_at(point)
            if edges in ("tl", "rb", "lt", "br"):
                shape = Qt.CursorShape.SizeFDiagCursor
            elif edges in ("rt", "lb"):
                shape = Qt.CursorShape.SizeBDiagCursor
            elif edges in ("l", "r"):
                shape = Qt.CursorShape.SizeHorCursor
            elif edges in ("t", "b"):
                shape = Qt.CursorShape.SizeVerCursor
            elif self.crop_rect().contains(point):
                shape = Qt.CursorShape.SizeAllCursor
        self.setCursor(shape)

    # -- painting -------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        background = QLinearGradient(0, 0, 0, self.height())
        background.setColorAt(0, QColor("#5a4319"))
        background.setColorAt(1, QColor("#4a5019"))
        painter.fillRect(self.rect(), background)
        self._paint_picture(painter)
        if not self.tool:
            self._paint_handles(painter)
        self._paint_buttons(painter)
        self._paint_caption(painter)

    def _paint_picture(self, painter: QPainter) -> None:
        shown = self.image_rect()
        painter.save()
        painter.drawImage(shown, self.document.image)
        painter.translate(shown.topLeft())
        painter.scale(self.scale(), self.scale())
        painter.setClipRect(self.document.bounds)
        for stroke in self.document.strokes:
            paint_stroke(painter, stroke)
        if self.typing:
            self._paint_caret(painter)
        painter.restore()
        outside = QPainterPath()
        outside.addRect(shown)
        inside = QPainterPath()
        inside.addRect(self.crop_rect())
        painter.fillPath(outside.subtracted(inside), QColor(0, 0, 0, 150))

    def _paint_caret(self, painter: QPainter) -> None:
        metrics = QFontMetricsF(text_font())
        baseline, line = text_lines(self.typing)[-1]
        x = baseline.x() + metrics.horizontalAdvance(line) + 2
        painter.setPen(QPen(self.typing.color, 2))
        painter.drawLine(
            QPointF(x, baseline.y() - metrics.ascent()),
            QPointF(x, baseline.y() + metrics.descent()),
        )

    def _paint_handles(self, painter: QPainter) -> None:
        r = self.crop_rect().adjusted(-5, -5, 5, 5)
        length = min(30.0, r.width() / 3, r.height() / 3)
        path = QPainterPath()
        for x, dx in ((r.left(), 1), (r.right(), -1)):
            for y, dy in ((r.top(), 1), (r.bottom(), -1)):
                path.moveTo(x, y + dy * length)
                path.quadTo(x, y, x + dx * length, y)
        c = r.center()
        for y in (r.top(), r.bottom()):
            path.moveTo(c.x() - length, y)
            path.lineTo(c.x() + length, y)
        for x in (r.left(), r.right()):
            path.moveTo(x, c.y() - length)
            path.lineTo(x, c.y() + length)
        painter.setPen(
            QPen(INK, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def _paint_buttons(self, painter: QPainter) -> None:
        rects = self.buttons()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(DARK)
        painter.drawEllipse(rects["delete"])
        painter.drawEllipse(rects["files"])
        painter.drawRoundedRect(rects["draw"].united(rects["share"]), 36, 36)
        painter.setBrush(GOLD)
        painter.drawEllipse(rects["save"])
        if self.tool:
            first = rects.get(PEN, rects[COLORS[0]])
            strip = first.united(rects["undo"]).adjusted(-10, -8, 10, 8)
            painter.setBrush(DARK)
            painter.drawRoundedRect(strip, 30, 30)

        for name, rect in rects.items():
            selected = (
                name == self.tool
                or (name == "draw" and self.tool in (PEN, HIGHLIGHTER))
                or (name == "files" and self.browser.isVisible())
            )
            if name in COLORS:
                chosen = self.tool and self.colors[self.tool] == QColor(name)
                painter.setPen(QPen(INK, 3) if chosen else Qt.PenStyle.NoPen)
                painter.setBrush(QColor(name))
                painter.drawEllipse(rect.adjusted(8, 8, -8, -8))
                continue
            if selected:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 45))
                painter.drawEllipse(rect.adjusted(3, 3, -3, -3))
            self._paint_icon(painter, name, rect)

    def _paint_icon(self, painter: QPainter, name: str, rect: QRectF) -> None:
        """Icons are drawn on a 48x48 grid centred on (0, 0)."""
        painter.save()
        painter.translate(rect.center())
        size = rect.width() / 72
        painter.scale(size, size)
        if name in (PEN, HIGHLIGHTER, "undo"):
            painter.scale(1.15, 1.15)
        color = DARK if name == "save" else INK
        pen = QPen(
            color,
            3.5,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        if name == "delete":
            path.moveTo(-13, -13)
            path.lineTo(13, 13)
            path.moveTo(13, -13)
            path.lineTo(-13, 13)
        elif name == "files":
            path.moveTo(-16, 14)
            path.lineTo(-16, -13)
            path.lineTo(-5, -13)
            path.lineTo(0, -7)
            path.lineTo(16, -7)
            path.lineTo(16, 14)
            path.closeSubpath()
        elif name == "save":
            path.moveTo(-15, 1)
            path.lineTo(-5, 13)
            path.lineTo(15, -13)
        elif name == "share":
            path.moveTo(-7, -7)
            path.lineTo(-13, -7)
            path.lineTo(-13, 19)
            path.lineTo(13, 19)
            path.lineTo(13, -7)
            path.lineTo(7, -7)
            path.moveTo(0, 7)
            path.lineTo(0, -21)
            path.moveTo(-8, -13)
            path.lineTo(0, -21)
            path.lineTo(8, -13)
        elif name in ("draw", PEN):
            # a pencil, so it is not mistaken for a text button
            if name == "draw":
                path.addEllipse(QPointF(0, 0), 22, 22)
            path.moveTo(-12, 12)
            path.lineTo(-10, 4)
            path.lineTo(6, -12)
            path.lineTo(12, -6)
            path.lineTo(-4, 10)
            path.closeSubpath()
            path.moveTo(2, -8)
            path.lineTo(8, -2)
        elif name == TEXT:
            path.moveTo(-13, -9)
            path.lineTo(-13, -15)
            path.lineTo(13, -15)
            path.lineTo(13, -9)
            path.moveTo(0, -15)
            path.lineTo(0, 16)
            path.moveTo(-6, 16)
            path.lineTo(6, 16)
        elif name == HIGHLIGHTER:
            path.moveTo(-8, 8)
            path.lineTo(6, -14)
            path.lineTo(14, -8)
            path.lineTo(0, 13)
            path.closeSubpath()
            path.moveTo(-15, 18)
            path.lineTo(15, 18)
        elif name == "undo":
            path.moveTo(-6, -12)
            path.lineTo(-13, -5)
            path.lineTo(-6, 2)
            path.moveTo(-13, -5)
            path.lineTo(4, -5)
            path.cubicTo(18, -5, 18, 13, 4, 13)
            path.lineTo(-6, 13)
        painter.drawPath(path)
        painter.restore()

    def _paint_caption(self, painter: QPainter) -> None:
        text = self.message
        if not text and self.browser.isVisible():
            text = "Pick a picture. Backspace: up a folder, Esc: close the panel"
        elif not text and self.tool == TEXT:
            text = "Click and type. Enter: done, Shift+Enter: new line"
        elif not text:
            text = "Draw on the picture" if self.tool else "Drag the handles to crop"
        font = QFont(self.font())
        font.setPixelSize(22)
        painter.setFont(font)
        painter.setPen(INK if self.message else QColor("#b9c268"))
        area = QRectF(0, self.height() - 52, self.width(), 34)
        painter.drawText(area, Qt.AlignmentFlag.AlignCenter, text)
