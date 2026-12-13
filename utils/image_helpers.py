# utils/image_helpers.py
import io
from pathlib import Path
from PIL import Image, ImageEnhance
from PyQt6.QtGui import QImage, QPixmap


def trim_and_fit_icon(pil_img: Image.Image, target_size: int) -> Image.Image:
    """裁剪四周透明/浅色多余边距，按比例放入 target_size x target_size 正方形画布"""
    rgba = pil_img.convert("RGBA")
    bbox = rgba.getbbox()
    cropped = rgba.crop(bbox) if bbox else rgba

    cw, ch = cropped.size
    if cw <= 0 or ch <= 0:
        return Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))

    scale = min(target_size / cw, target_size / ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (target_size, target_size), (0, 0, 0, 0))
    ox = (target_size - nw) // 2
    oy = (target_size - nh) // 2
    canvas.paste(resized, (ox, oy), resized)
    return canvas


def load_trimmed_pixmap(img_path: Path, size: int, darken: bool = False) -> QPixmap:
    """从本地图片路径加载并裁边缩放到指定正方形尺寸，可选压暗以生成悬停态图标"""
    if not img_path or not img_path.exists():
        return QPixmap()
    try:
        raw_pil = Image.open(img_path)
        fitted = trim_and_fit_icon(raw_pil, size)
        if darken:
            fitted = ImageEnhance.Brightness(fitted).enhance(0.55)
            fitted = ImageEnhance.Contrast(fitted).enhance(1.15)
        buf = io.BytesIO()
        fitted.save(buf, format="PNG")
        qimg = QImage.fromData(buf.getvalue())
        return QPixmap.fromImage(qimg)
    except Exception:
        return QPixmap()