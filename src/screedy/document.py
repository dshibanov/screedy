"""The picture being edited: crop rectangle and strokes, in image pixels."""

from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

PEN, HIGHLIGHTER, TEXT = "pen", "highlighter", "text"
TEXT_SIZE = 32
WIDTHS = {PEN: 5.0, HIGHLIGHTER: 26.0}
MIN_CROP = 16.0


@dataclass
class Stroke:
    tool: str
    color: QColor
    points: list[QPointF] = field(default_factory=list)
    text: str = ""  # only for TEXT, anchored at points[0]


def text_font() -> QFont:
    font = QFont()
    font.setPixelSize(TEXT_SIZE)
    font.setBold(True)
    return font


def text_lines(stroke: Stroke) -> list[tuple[QPointF, str]]:
    """Each line with its baseline; the anchor is the middle of the first line."""
    metrics = QFontMetricsF(text_font())
    anchor = stroke.points[0]
    first = anchor.y() + (metrics.ascent() - metrics.descent()) / 2
    return [
        (QPointF(anchor.x(), first + number * metrics.lineSpacing()), line)
        for number, line in enumerate(stroke.text.split("\n"))
    ]


def paint_stroke(painter: QPainter, stroke: Stroke) -> None:
    color = QColor(stroke.color)
    painter.save()
    if stroke.tool == TEXT:
        painter.setFont(text_font())
        painter.setPen(color)
        for baseline, line in text_lines(stroke):
            painter.drawText(baseline, line)
        painter.restore()
        return
    if stroke.tool == HIGHLIGHTER:
        color.setAlpha(120)
        # Multiply keeps the text under the highlight dark and readable.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
    width = WIDTHS[stroke.tool]
    if len(stroke.points) == 1:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(stroke.points[0], width / 2, width / 2)
    else:
        path = QPainterPath(stroke.points[0])
        for point in stroke.points[1:]:
            path.lineTo(point)
        pen = QPen(color, width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
    painter.restore()


class Document:
    def __init__(self, image: QImage):
        self.image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.image.setDevicePixelRatio(1.0)
        self.bounds = QRectF(0, 0, image.width(), image.height())
        self.crop = QRectF(self.bounds)
        self.strokes: list[Stroke] = []

    def undo(self) -> None:
        if self.strokes:
            self.strokes.pop()

    def resize_crop(self, start: QRectF, edges: str, dx: float, dy: float) -> None:
        """Move the named edges ("l", "r", "t", "b") of `start` by (dx, dy)."""
        rect, bounds = QRectF(start), self.bounds
        min_w = min(MIN_CROP, bounds.width())
        min_h = min(MIN_CROP, bounds.height())
        if "l" in edges:
            rect.setLeft(min(max(start.left() + dx, bounds.left()), start.right() - min_w))
        if "r" in edges:
            rect.setRight(max(min(start.right() + dx, bounds.right()), start.left() + min_w))
        if "t" in edges:
            rect.setTop(min(max(start.top() + dy, bounds.top()), start.bottom() - min_h))
        if "b" in edges:
            rect.setBottom(max(min(start.bottom() + dy, bounds.bottom()), start.top() + min_h))
        self.crop = rect

    def move_crop(self, start: QRectF, dx: float, dy: float) -> None:
        x = min(max(start.x() + dx, 0.0), self.bounds.width() - start.width())
        y = min(max(start.y() + dy, 0.0), self.bounds.height() - start.height())
        self.crop = QRectF(x, y, start.width(), start.height())

    def crop_pixels(self) -> QRect:
        left, top = round(self.crop.left()), round(self.crop.top())
        right, bottom = round(self.crop.right()), round(self.crop.bottom())
        return QRect(left, top, right - left, bottom - top)

    def render(self) -> QImage:
        """The final picture: strokes applied, then cropped."""
        result = self.image.copy()
        painter = QPainter(result)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for stroke in self.strokes:
            paint_stroke(painter, stroke)
        painter.end()
        return result.copy(self.crop_pixels())
