"""打包免安装单文件 EXE（PyInstaller --onefile --windowed）。

用法：
    python tools/build_exe.py

产物：dist/HIDBatteryHub.exe —— 双击即用。运行期目录（都在 EXE 旁边）：

    config/profiles.json     接口配置
    protocols/               AI 接入包装好的用户插件（自动加载）
    assets/icons/            用户上传的设备图标
    data/history.db          电量历史

打包时对 PySide6 应用白名单裁剪：只保留 Qt 核心（Core/Gui/Widgets）、
Windows 平台插件、默认样式，以及设备图标上传会用到的 JPEG/WebP/ICO 解码插件。
opengl32sw.dll、QtNetwork/QtSvg、Qt 翻译文件与其它未用插件不进包。

换电脑时只拷 EXE 也能跑；把整目录拷过去则连配置与历史一起带走。
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, "build")
DIST = os.path.join(ROOT, "dist")

sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import branding                                    # noqa: E402

ICON = os.path.join(BUILD, branding.EXE_STEM + ".ico")
VERSION_FILE = os.path.join(BUILD, "version_info.txt")
SPEC_FILE = os.path.join(BUILD, branding.EXE_STEM + ".spec")

# PySide6 白名单：路径相对于 PySide6/，统一小写并用正斜杠比较。
# 只保留应用实际会加载的 Qt 库与插件；其余 Qt 内容一律过滤。
PYSIDE_KEEP = frozenset({
    # Qt 核心库与绑定
    "qt6core.dll",
    "qt6gui.dll",
    "qt6widgets.dll",
    "qtcore.pyd",
    "qtgui.pyd",
    "qtwidgets.pyd",
    "pyside6.abi3.dll",
    # PySide6 随附的 MSVC 运行库
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
})
PYSIDE_KEEP_PLUGINS = frozenset({
    "platforms/qwindows.dll",           # Windows QPA 平台插件
    "styles/qmodernwindowsstyle.dll",   # Windows 11 默认样式
    "imageformats/qjpeg.dll",           # 图标上传：jpg/jpeg
    "imageformats/qwebp.dll",           # 图标上传：webp
    "imageformats/qico.dll",            # 图标上传：ico
})

# EXE「属性 → 详细信息」里显示的字段
VERSION_TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={vers},
    prodvers={vers},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '080404b0',
        [StringStruct('CompanyName', '{company}'),
         StringStruct('FileDescription', '{desc}'),
         StringStruct('FileVersion', '{filever}'),
         StringStruct('InternalName', '{stem}'),
         StringStruct('LegalCopyright', '{copyright}'),
         StringStruct('OriginalFilename', '{stem}.exe'),
         StringStruct('ProductName', '{name}'),
         StringStruct('ProductVersion', '{version}')])
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""

SPEC_TEMPLATE = '''# -*- mode: python ; coding: utf-8 -*-
import sys

sys.path.insert(0, {root!r})
from PyInstaller.utils.hooks import collect_all, collect_submodules  # noqa: E402
from tools.build_exe import allow_pyside_entry  # noqa: E402

_hid_datas, _hid_bins, _hid_imports = collect_all("hid")
a = Analysis(
    [{main!r}],
    pathex=[],
    binaries=_hid_bins,
    datas=_hid_datas,
    hiddenimports=collect_submodules("app") + list(_hid_imports),
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
    optimize=0,
)
_before_b, _before_d = len(a.binaries), len(a.datas)
a.binaries = [e for e in a.binaries if allow_pyside_entry(e[0])]
a.datas = [e for e in a.datas if allow_pyside_entry(e[0])]
print(f"[trim] 白名单过滤: binaries {{_before_b}}->{{len(a.binaries)}}, "
      f"datas {{_before_d}}->{{len(a.datas)}}")
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name={name!r},
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[{icon!r}],
    version={version_file!r},
)
'''


def allow_pyside_entry(dest: str) -> bool:
    """PySide6 条目白名单：非 PySide6 条目放行，PySide6 内只保留必需核心与插件。"""
    norm = dest.replace("\\", "/").lower()
    prefix = "pyside6/"
    if not norm == "pyside6" and not norm.startswith(prefix):
        return True
    rel = norm[len(prefix):]
    if rel in PYSIDE_KEEP:
        return True
    if rel.startswith("plugins/"):
        return rel[len("plugins/"):] in PYSIDE_KEEP_PLUGINS
    return False


def write_version_file(path: str) -> str:
    """生成 PyInstaller 用的版本资源，让 EXE 属性里显示文件版本 = branding.VERSION。"""
    v = branding.version_tuple()
    text = VERSION_TEMPLATE.format(
        vers=v,
        filever=".".join(str(x) for x in v),
        version=branding.VERSION,
        name=branding.APP_NAME,
        stem=branding.EXE_STEM,
        desc=f"{branding.APP_NAME} · {branding.TAGLINE}",
        company=branding.APP_NAME,
        copyright="Copyright (c) 2026 StrelitziaZYN",
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def write_spec(path: str) -> str:
    """生成带 PySide6 白名单过滤的 PyInstaller spec。"""
    text = SPEC_TEMPLATE.format(
        root=ROOT,
        main=os.path.join(ROOT, "main.py"),
        name=branding.EXE_STEM,
        icon=ICON,
        version_file=VERSION_FILE,
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return path


def verify_archive(exe: str) -> bool:
    """确认最终 EXE 归档里没有白名单之外的 PySide6 条目。"""
    from PyInstaller.archive.readers import CArchiveReader

    toc = CArchiveReader(exe).toc
    bad = [(name, v[1]) for name, v in toc.items() if not allow_pyside_entry(name)]
    kept = [name for name in toc if name.replace("\\", "/").lower().startswith("pyside6/")]
    if bad:
        print(f"[trim] 发现白名单外的 PySide6 条目 {len(bad)} 个:")
        for name, size in sorted(bad, key=lambda x: -x[1])[:10]:
            print(f"  {name}  {size / 1048576:.2f} MB")
        return False
    print(f"[trim] 归档校验通过: PySide6 保留 {len(kept)} 项，无白名单外条目")
    return True


def main() -> int:
    from make_ico import make_icon

    os.makedirs(BUILD, exist_ok=True)
    make_icon(ICON)
    print("图标:", ICON, os.path.getsize(ICON), "bytes")
    write_version_file(VERSION_FILE)
    print("版本资源:", VERSION_FILE, "文件版本", ".".join(map(str, branding.version_tuple())))
    write_spec(SPEC_FILE)
    print("spec:", SPEC_FILE)

    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--distpath", DIST,
        "--workpath", os.path.join(BUILD, "work"),
        SPEC_FILE,
    ]
    print("PyInstaller:", " ".join(args[2:]))
    code = subprocess.call(args, cwd=ROOT)
    if code != 0:
        print("打包失败，退出码", code)
        return code

    exe = os.path.join(DIST, branding.EXE_STEM + ".exe")
    if not verify_archive(exe):
        print("打包结果未通过白名单校验:", exe)
        return 1
    print("完成:", exe, round(os.path.getsize(exe) / 1048576, 1), "MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
