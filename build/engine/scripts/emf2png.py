# -*- coding: utf-8 -*-
"""EMF/WMF -> PNG（GDI+ 直调，无 .NET、无外部依赖）"""
import ctypes, os, uuid

_gp = ctypes.windll.gdiplus
_tok = ctypes.c_void_p()


class _StartInput(ctypes.Structure):
    _fields_ = [("GdiplusVersion", ctypes.c_uint32),
                ("DebugEventCallback", ctypes.c_void_p),
                ("SuppressBackgroundThread", ctypes.c_int),
                ("SuppressExternalCodecs", ctypes.c_int)]


def _init():
    if _tok.value:
        return
    inp = _StartInput(1, None, 0, 0)
    _gp.GdiplusStartup(ctypes.byref(_tok), ctypes.byref(inp), None)


def _guid(s):
    u = uuid.UUID(s)
    class GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_uint32), ("Data2", ctypes.c_uint16),
                    ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]
    g = GUID()
    g.Data1 = u.time_low
    g.Data2 = u.time_mid
    g.Data3 = u.time_hi_version
    for i, b in enumerate(u.bytes[8:]):
        g.Data4[i] = b
    return g


PNG_CLSID = None


def convert(src, dst, scale=1.0):
    global PNG_CLSID
    _init()
    if PNG_CLSID is None:
        PNG_CLSID = _guid("557CF406-1A04-11D3-9A73-0000F81EF32E")

    img = ctypes.c_void_p()
    st = _gp.GdipLoadImageFromFile(ctypes.c_wchar_p(os.path.abspath(src)),
                                   ctypes.byref(img))
    if st != 0:
        raise RuntimeError("GdipLoadImageFromFile %d" % st)
    w = ctypes.c_uint(); h = ctypes.c_uint()
    _gp.GdipGetImageWidth(img, ctypes.byref(w))
    _gp.GdipGetImageHeight(img, ctypes.byref(h))
    W = max(1, int(w.value * scale)); H = max(1, int(h.value * scale))

    bmp = ctypes.c_void_p()
    # PixelFormat32bppARGB = 0x0026200A
    st = _gp.GdipCreateBitmapFromScan0(W, H, 0, 0x0026200A, None, ctypes.byref(bmp))
    if st != 0:
        raise RuntimeError("GdipCreateBitmapFromScan0 %d" % st)

    g = ctypes.c_void_p()
    _gp.GdipGetImageGraphicsContext(bmp, ctypes.byref(g))
    # 必须留透明底：EMF 的绘制指令本身不含背景，PowerPoint 显示时也是透明的。
    # 填白底会在有底色的页面上贴出一块白方块（公式/例题区域最显眼）。
    _gp.GdipGraphicsClear(g, 0x00000000)
    _gp.GdipSetInterpolationMode(g, 7)            # HighQualityBicubic
    _gp.GdipSetSmoothingMode(g, 4)
    _gp.GdipSetPixelOffsetMode(g, 2)
    _gp.GdipDrawImageRectI(g, img, 0, 0, W, H)

    st = _gp.GdipSaveImageToFile(bmp, ctypes.c_wchar_p(os.path.abspath(dst)),
                                 ctypes.byref(PNG_CLSID), None)
    _gp.GdipDeleteGraphics(g)
    _gp.GdipDisposeImage(bmp)
    _gp.GdipDisposeImage(img)
    if st != 0:
        raise RuntimeError("GdipSaveImageToFile %d" % st)
    return W, H


if __name__ == "__main__":
    import sys
    print(convert(sys.argv[1], sys.argv[2]))
