"""证件照本地抠图。模型只在首次选择新底色时加载。"""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageFilter

MODEL = Path(__file__).resolve().parent / "assets" / "modnet_photographic_portrait_matting.onnx"
COLORS = {"原底": None, "白底": "#FFFFFF", "蓝底": "#438EDB", "红底": "#D9001B"}


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort

    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(str(MODEL), sess_options=options, providers=["CPUExecutionProvider"])


def portrait_mask(image, rotation=0):
    """用正向人像推理，把蒙版转回原图方向，便于与裁切参数共用。"""
    import numpy as np

    if rotation:
        image = image.rotate(-rotation, expand=True)
    scale = min(512 / min(image.size), 896 / max(image.size))
    size = tuple(max(64, round(v * scale / 32) * 32) for v in image.size)
    small = image.resize(size, Image.Resampling.LANCZOS)
    pixels = np.asarray(small, dtype=np.float32) / 127.5 - 1.0
    tensor = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None])
    session = _session()
    matte = session.run(None, {session.get_inputs()[0].name: tensor})[0][0, 0]
    if not np.isfinite(matte).all() or (matte > 0.85).mean() < 0.01 or (matte < 0.15).mean() < 0.01:
        raise ValueError("未能分清人像和背景。请检查人像方向，或换用背景更清晰的照片。")
    # 压平接近透明和不透明的杂色，保留发丝的半透明过渡。
    alpha = np.clip((matte - 0.03) / 0.94, 0, 1)
    # 只有大部分背景像素接近同一种颜色时，才能可靠地扣除原底色。
    rgb = np.asarray(small).astype(np.int16)
    samples = rgb[alpha == 0][::8]
    old_color = None
    if len(samples) >= 64:
        color = np.median(samples, axis=0).round().astype(np.int16)
        if (np.max(np.abs(samples - color), axis=1) <= 15).mean() >= 0.85:
            old_color = tuple(map(int, color))
            # 修补衣领、面部等被误判为背景的内孔。向内收 2 像素，避开发丝和轮廓。
            distinct = np.max(np.abs(rgb - color), axis=2) > 38
            solid = distinct & (alpha > 0.9)
            left = np.maximum.accumulate(solid, axis=1)
            right = np.maximum.accumulate(solid[:, ::-1], axis=1)[:, ::-1]
            # 先闭合衣服上因颜色渐变形成的单像素缝隙，再略微收缩修补范围。
            inside = Image.fromarray((distinct & left & right).astype(np.uint8))
            interior = inside.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(7))
            alpha[np.asarray(interior) > 0] = 1
    mask = Image.fromarray(np.rint(alpha * 255).astype(np.uint8))
    if rotation:
        mask = mask.rotate(rotation, expand=True)
    if old_color is not None:
        mask.info["old_background"] = old_color
    return mask


def replace_background(photo, alpha, color, old_color=None):
    """纯色原底的边缘已含旧底色。先扣掉这部分，再按透明度叠上新底色。"""
    result = Image.composite(photo, Image.new("RGB", photo.size, color), alpha)
    if old_color is None:
        return result
    import numpy as np

    # 分行处理大尺寸自定义照片，只校正半透明边缘，保留不透明区域的像素。
    new = np.asarray(ImageColor.getrgb(color), dtype=np.float32)
    old = np.asarray(old_color, dtype=np.float32)
    for top in range(0, photo.height, 256):
        box = (0, top, photo.width, min(top + 256, photo.height))
        matte = np.asarray(alpha.crop(box))
        edge = (matte > 0) & (matte < 255)
        if not edge.any():
            continue
        a = matte[edge, None].astype(np.float32) / 255
        pixels = np.asarray(photo.crop(box))[edge]
        foreground = np.clip(pixels - (1 - a) * old, 0, 255 * a)
        strip = np.array(result.crop(box))
        strip[edge] = np.rint(foreground + (1 - a) * new).astype(np.uint8)
        result.paste(Image.fromarray(strip), (0, top))
    return result
