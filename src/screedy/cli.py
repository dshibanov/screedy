"""Command line entry point."""

import argparse
import signal
import sys
import time
from pathlib import Path

from PySide6.QtCore import QDir, QLockFile, Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication, QImage
from PySide6.QtWidgets import QApplication

from screedy import __version__, system
from screedy.document import Document
from screedy.editor import Editor


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="screedy",
        description="Take a screenshot, then crop, draw on it, save it or copy it.",
    )
    parser.add_argument(
        "image", nargs="?", type=Path, help="edit this image instead of capturing"
    )
    parser.add_argument(
        "-d",
        "--directory",
        type=Path,
        default=system.default_directory(),
        help="where the check button saves (default: %(default)s)",
    )
    parser.add_argument(
        "--delay", type=float, default=0.0, help="seconds to wait before capturing"
    )
    parser.add_argument("--version", action="version", version=f"screedy {__version__}")
    return parser.parse_args(argv)


def show_fullscreen(editor: Editor) -> None:
    """Cover the screen under the pointer, bypassing tiling window managers."""
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    editor.setWindowFlags(
        Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.WindowStaysOnTopHint
        | Qt.WindowType.X11BypassWindowManagerHint
    )
    editor.setGeometry(screen.geometry())
    editor.show()

    def grab() -> None:
        if editor.isVisible():
            editor.raise_()
            editor.activateWindow()
            editor.grabKeyboard()

    # The window manager may still hold the keyboard while the hotkey is down,
    # so try again a few times.
    for delay in (0, 100, 300, 700, 1500):
        QTimer.singleShot(delay, grab)


def fail(message: str) -> int:
    print(f"screedy: {message}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    app = QApplication(["screedy"])
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    lock = QLockFile(QDir.temp().filePath(f"screedy-{Path.home().name}.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        return fail("already running")

    try:
        if args.image:
            image = QImage(str(args.image))
            if image.isNull():
                return fail(f"cannot open image: {args.image}")
        else:
            time.sleep(max(args.delay, 0.0))
            image = system.capture_screen()
    except RuntimeError as error:
        return fail(str(error))

    editor = Editor(Document(image), args.directory.expanduser())
    show_fullscreen(editor)
    app.exec()
    if editor.saved_path:
        print(editor.saved_path)
    return 0
