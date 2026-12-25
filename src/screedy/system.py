"""Everything that talks to the outside world: capture, clipboard, files."""

import subprocess
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImage


def default_directory() -> Path:
    pictures = Path.home() / "Pictures"
    for name in ("screenshots", "Screenshots"):
        if (pictures / name).is_dir():
            return pictures / name
    return pictures / "screenshots"


def capture_screen() -> QImage:
    """Grab the whole X11 screen, without the mouse cursor."""
    try:
        data = subprocess.run(
            ["maim", "--hidecursor"], check=True, capture_output=True, timeout=15
        ).stdout
    except FileNotFoundError:
        raise RuntimeError("maim is not installed") from None
    except subprocess.SubprocessError as error:
        detail = (getattr(error, "stderr", b"") or b"").decode(errors="replace").strip()
        raise RuntimeError(f"maim failed: {detail or error}") from None
    image = QImage.fromData(data, "PNG")
    if image.isNull():
        raise RuntimeError("maim returned no image")
    return image


def png_bytes(image: QImage) -> bytes:
    array = QByteArray()
    buffer = QBuffer(array)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError("could not encode PNG")
    return bytes(array.data())


def copy_to_clipboard(image: QImage) -> None:
    """xclip stays in the background, so the image survives after we exit."""
    try:
        subprocess.run(
            ["xclip", "-selection", "clipboard", "-t", "image/png"],
            input=png_bytes(image),
            check=True,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except FileNotFoundError:
        raise RuntimeError("xclip is not installed") from None
    except subprocess.SubprocessError as error:
        raise RuntimeError(f"xclip failed: {error}") from None


def save_png(image: QImage, directory: Path) -> Path:
    """Save under a timestamped name. An existing file is never overwritten."""
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"screedy-{datetime.now():%Y%m%d-%H%M%S}"
    path = directory / f"{stem}.png"
    number = 1
    data = png_bytes(image)
    while True:
        try:
            with path.open("xb") as file:
                file.write(data)
            return path
        except FileExistsError:
            number += 1
            path = directory / f"{stem}-{number}.png"
