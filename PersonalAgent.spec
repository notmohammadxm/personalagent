from PyInstaller.utils.hooks import collect_all, collect_submodules

qt_datas, qt_bins, qt_hidden = collect_all("PySide6")
bale_datas, bale_bins, bale_hidden = collect_all("balelink")
try:
    aiobale_hidden = collect_submodules("aiobale")
except Exception:
    aiobale_hidden = []
try:
    keyring_hidden = collect_submodules("keyring.backends")
except Exception:
    keyring_hidden = []

app_analysis = Analysis(
    ["app.py"], pathex=[], binaries=qt_bins + bale_bins,
    datas=qt_datas + bale_datas,
    hiddenimports=qt_hidden + bale_hidden + aiobale_hidden + keyring_hidden,
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy"], noarchive=False,
)
app_pyz = PYZ(app_analysis.pure)
app_exe = EXE(
    app_pyz, app_analysis.scripts, [], exclude_binaries=True,
    name="PersonalAgent", debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, disable_windowed_traceback=False,
)
app_collect = COLLECT(
    app_exe, app_analysis.binaries, app_analysis.datas,
    strip=False, upx=False, name="PersonalAgent",
)

login_analysis = Analysis(
    ["bale_login.py"], pathex=[], binaries=bale_bins, datas=bale_datas,
    hiddenimports=bale_hidden + aiobale_hidden, hookspath=[], hooksconfig={},
    runtime_hooks=[], excludes=[], noarchive=False,
)
login_pyz = PYZ(login_analysis.pure)
login_exe = EXE(
    login_pyz, login_analysis.scripts, login_analysis.binaries, login_analysis.datas,
    [], name="BaleLogin", debug=False, strip=False, upx=False, console=True,
)
