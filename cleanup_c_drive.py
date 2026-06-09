"""
C 盘清理工具 v2.0
功能：缓存清理、大文件扫描、磁盘空间分析、启动项管理、回收站清理
"""

import os
import sys
import shutil
import ctypes
import subprocess
import threading
import time
import winreg
import glob
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog

# ============================================================
# PyInstaller 兼容
# ============================================================
def _get_app_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

APP_DIR = _get_app_dir()

# ============================================================
# 常量
# ============================================================
APP_TITLE = "C 盘清理工具"
APP_VERSION = "2.0"
DRIVE = "C:\\"
USERPROFILE = os.environ.get("USERPROFILE", "C:\\Users\\Default")
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", os.path.join(USERPROFILE, "AppData", "Local"))
APPDATA = os.environ.get("APPDATA", os.path.join(USERPROFILE, "AppData", "Roaming"))
WINDOWS_DIR = os.environ.get("WINDIR", "C:\\Windows")
TEMP_DIR = os.environ.get("TEMP", os.path.join(LOCALAPPDATA, "Temp"))
PROGRAM_DATA = os.environ.get("ProgramData", "C:\\ProgramData")
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW

# ============================================================
# 配色
# ============================================================
class C:
    BG = "#F1F5F9"
    CARD = "#FFFFFF"
    PRIMARY = "#2563EB"
    PRIMARY_DARK = "#1D4ED8"
    PRIMARY_LIGHT = "#DBEAFE"
    SUCCESS = "#059669"
    SUCCESS_BG = "#D1FAE5"
    WARNING = "#D97706"
    WARNING_BG = "#FEF3C7"
    DANGER = "#DC2626"
    DANGER_BG = "#FEE2E2"
    TEXT = "#1E293B"
    TEXT2 = "#64748B"
    TEXT3 = "#94A3B8"
    BORDER = "#E2E8F0"
    HEADER = "#1E40AF"
    TAB_BG = "#E2E8F0"
    TAB_ACTIVE = "#FFFFFF"
    TREE_SEL = "#2563EB"
    TREE_SEL_BG = "#DBEAFE"

# ============================================================
# 工具函数
# ============================================================
def _p(*parts):
    return os.path.join(*parts)

def fmt_size(n):
    if n <= 0: return "0 B"
    for u in ["B", "KB", "MB", "GB", "TB"]:
        if n < 1024: return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} PB"

def dir_size(path, max_depth=3):
    total = 0
    if max_depth <= 0: return 0
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_file(follow_symlinks=False):
                        total += e.stat().st_size
                    elif e.is_dir(follow_symlinks=False):
                        total += dir_size(e.path, max_depth - 1)
                except (PermissionError, OSError): continue
    except (PermissionError, OSError, FileNotFoundError): pass
    return total

def dir_size_exact(path):
    total = 0
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_file(follow_symlinks=False):
                        total += e.stat().st_size
                    elif e.is_dir(follow_symlinks=False):
                        total += dir_size_exact(e.path)
                except (PermissionError, OSError): continue
    except (PermissionError, OSError, FileNotFoundError): pass
    return total

def disk_info(drive):
    try:
        t, u, f = shutil.disk_usage(drive)
        return {"total": t, "used": u, "free": f}
    except OSError:
        return {"total": 1, "used": 0, "free": 0}

def is_admin():
    try: return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except: return False

def del_path(p):
    try:
        if not os.path.exists(p): return 0
        sz = dir_size_exact(p) if os.path.isdir(p) else os.path.getsize(p)
        if os.path.isdir(p): shutil.rmtree(p, ignore_errors=True)
        else: os.remove(p)
        return sz
    except: return 0

def del_contents(p):
    freed = 0
    try:
        if not os.path.isdir(p): return 0
        for item in os.listdir(p):
            ip = os.path.join(p, item)
            try:
                if os.path.isfile(ip) or os.path.islink(ip):
                    sz = os.path.getsize(ip); os.remove(ip); freed += sz
                elif os.path.isdir(ip):
                    sz = dir_size_exact(ip); shutil.rmtree(ip, ignore_errors=True); freed += sz
            except: continue
    except: pass
    return freed

def del_pattern(p, patterns=("thumbcache_*.db",)):
    freed = 0
    try:
        if not os.path.isdir(p): return 0
        for pat in patterns:
            for f in glob.glob(os.path.join(p, pat)):
                try: sz = os.path.getsize(f); os.remove(f); freed += sz
                except: continue
    except: pass
    return freed

def empty_recycle_bin():
    try:
        SHERB_NOCONFIRMATION = 0x00000001
        SHERB_NOPROGRESSUI = 0x00000002
        SHERB_NOSOUND = 0x00000004
        flags = SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
        return True
    except: return False

def get_recycle_bin_size():
    try:
        ps = subprocess.run(
            ["powershell", "-Command",
             "(New-Object -ComObject Shell.Application).NameSpace(0xa).Items() | Measure-Object -Property Size -Sum | Select-Object -ExpandProperty Sum"],
            capture_output=True, text=True, timeout=10, creationflags=_NO_WINDOW
        )
        return int(ps.stdout.strip()) if ps.stdout.strip().isdigit() else 0
    except: return 0

# ============================================================
# 清理项配置
# ============================================================
class CleanItem:
    def __init__(self, key, name, desc, dirs, mode="dir", icon=""):
        self.key = key; self.name = name; self.desc = desc
        self.dirs = dirs; self.mode = mode; self.icon = icon
        self.size = 0; self.checked = True

CLEAN_ITEMS = [
    CleanItem("updater", "Updater 更新缓存",
              "formula-ocr、espc、Quark、QQ Guild 更新包残留",
              [_p(LOCALAPPDATA,"formula-ocr-updater"), _p(LOCALAPPDATA,"espc-updater"),
               _p(LOCALAPPDATA,"QuarkUpdater"), _p(LOCALAPPDATA,"qq_guild-updater")], icon="U"),
    CleanItem("edge", "Edge 浏览器缓存",
              "网页缓存、GPU 着色器、Service Worker 缓存",
              [_p(LOCALAPPDATA,"Microsoft","Edge","User Data","Default","Cache"),
               _p(LOCALAPPDATA,"Microsoft","Edge","User Data","Default","Code Cache"),
               _p(LOCALAPPDATA,"Microsoft","Edge","User Data","Default","GPUCache"),
               _p(LOCALAPPDATA,"Microsoft","Edge","User Data","GrShaderCache"),
               _p(LOCALAPPDATA,"Microsoft","Edge","User Data","ShaderCache"),
               _p(LOCALAPPDATA,"Microsoft","Edge","User Data","Default","Service Worker","CacheStorage"),
               _p(LOCALAPPDATA,"Microsoft","Edge","User Data","Default","Service Worker","ScriptCache")], icon="E"),
    CleanItem("quark", "Quark 浏览器缓存",
              "网页缓存、着色器缓存、崩溃报告",
              [_p(LOCALAPPDATA,"Quark","User Data","Default","Cache"),
               _p(LOCALAPPDATA,"Quark","User Data","Default","Code Cache"),
               _p(LOCALAPPDATA,"Quark","User Data","Default","GPUCache"),
               _p(LOCALAPPDATA,"Quark","User Data","GrShaderCache"),
               _p(LOCALAPPDATA,"Quark","User Data","GraphiteDawnCache"),
               _p(LOCALAPPDATA,"Quark","User Data","ShaderCache"),
               _p(LOCALAPPDATA,"Quark","User Data","Crashpad"),
               _p(LOCALAPPDATA,"Quark","User Data","BrowserMetrics"),
               _p(LOCALAPPDATA,"Quark","aio_stat_libaem")], icon="Q"),
    CleanItem("brave", "Brave 浏览器缓存", "网页缓存",
              [_p(LOCALAPPDATA,"BraveSoftware","Brave-Browser","User Data","Default","Cache"),
               _p(LOCALAPPDATA,"BraveSoftware","Brave-Browser","User Data","Default","Code Cache"),
               _p(LOCALAPPDATA,"BraveSoftware","Brave-Browser","User Data","Default","GPUCache")], icon="B"),
    CleanItem("npm", "npm 缓存", "Node.js 包管理器下载缓存",
              [_p(APPDATA,"npm-cache"), _p(LOCALAPPDATA,"npm-cache")], icon="N"),
    CleanItem("temp", "Windows 临时文件", "系统和用户临时文件",
              [_p(WINDOWS_DIR,"Temp"), TEMP_DIR], mode="contents", icon="T"),
    CleanItem("officeplus", "OfficePLUS 缓存", "微软 OfficePLUS 插件缓存",
              [_p(LOCALAPPDATA,"OfficePLUS")], icon="O"),
    CleanItem("360zip", "360 压缩缓存", "360 压缩软件缓存",
              [_p(APPDATA,"360zip")], icon="Z"),
    CleanItem("adobe", "Adobe 缓存", "Adobe Dunamis 应用缓存",
              [_p(APPDATA,"com.adobe.dunamis")], icon="A"),
    CleanItem("ttkn", "TTKN/CAJViewer 缓存", "知网文献阅读器缓存",
              [_p(LOCALAPPDATA,"TTKN","cache"), _p(LOCALAPPDATA,"TTKN","cefCache")], icon="C"),
    CleanItem("fontcache", "Office 字体缓存", "Windows 和 Office 字体渲染缓存",
              [_p(LOCALAPPDATA,"Microsoft","FontCache")], icon="F"),
    CleanItem("outlook", "Outlook WebView 缓存", "Outlook 新版客户端 WebView 缓存",
              [_p(LOCALAPPDATA,"Microsoft","Olk","EBWebView","Default","Cache"),
               _p(LOCALAPPDATA,"Microsoft","Olk","EBWebView","Default","Code Cache"),
               _p(LOCALAPPDATA,"Microsoft","Olk","EBWebView","Default","GPUCache"),
               _p(LOCALAPPDATA,"Microsoft","Olk","EBWebView","GrShaderCache"),
               _p(LOCALAPPDATA,"Microsoft","Olk","EBWebView","ShaderCache")], icon="M"),
    CleanItem("misc", "其他应用缓存",
              "bilibili、百度网盘、Windsurf、夸克网盘等",
              [_p(APPDATA,"bilibili"), _p(APPDATA,"baidunetdisk"),
               _p(APPDATA,"Windsurf","Cache"), _p(APPDATA,"Windsurf","CachedData"),
               _p(APPDATA,"Windsurf","Code Cache"), _p(APPDATA,"Windsurf","GPUCache"),
               _p(APPDATA,"quark-cloud-drive","cache"), _p(APPDATA,"quark-cloud-drive","Cache"),
               _p(LOCALAPPDATA,"CxStudy")], icon="X"),
    CleanItem("wer", "Windows 错误报告", "错误报告队列和归档文件",
              [_p(PROGRAM_DATA,"Microsoft","Windows","WER","ReportQueue"),
               _p(PROGRAM_DATA,"Microsoft","Windows","WER","ReportArchive")], mode="contents", icon="W"),
    CleanItem("thumb", "缩略图缓存", "资源管理器缩略图缓存数据库",
              [_p(LOCALAPPDATA,"Microsoft","Windows","Explorer")], mode="pattern", icon="I"),
]

# ============================================================
# 磁盘概览组件
# ============================================================
class DiskBar(tk.Canvas):
    def __init__(self, master, **kw):
        super().__init__(master, height=36, bg=C.CARD, highlightthickness=0, **kw)
        self.bind("<Configure>", lambda e: self._draw())

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10: return
        info = disk_info(DRIVE)
        pct = info["used"] / info["total"] * 100
        # 背景条
        self.create_rectangle(0, 6, w, h-6, fill="#E2E8F0", outline="", width=0)
        # 使用条
        bw = max(1, int((w-4) * pct / 100))
        color = C.DANGER if pct > 90 else (C.WARNING if pct > 75 else C.PRIMARY)
        self.create_rectangle(2, 8, 2+bw, h-8, fill=color, outline="", width=0)
        # 文字
        self.create_text(w//2, h//2,
                         text=f"  {pct:.1f}%    {fmt_size(info['free'])} 可用 / {fmt_size(info['total'])} 总计",
                         fill=C.TEXT, font=("Microsoft YaHei UI", 10, "bold"))


# ============================================================
# 标签页 1：缓存清理
# ============================================================
class CacheTab(ttk.Frame):
    def __init__(self, master, log_func):
        super().__init__(master)
        self.log = log_func
        self.items = CLEAN_ITEMS
        self._scanning = False
        self._cleaning = False
        self._build_ui()

    def _build_ui(self):
        # 可滚动区域
        canvas = tk.Canvas(self, bg=C.BG, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.inner = ttk.Frame(canvas)
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.inner, anchor="nw", tags="inner")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig("inner", width=e.width))
        def _mw(e): canvas.yview_scroll(int(-1*(e.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _mw, add="+")

        # 磁盘概览
        self.disk_bar = DiskBar(self.inner)
        self.disk_bar.pack(fill="x", padx=16, pady=(16, 8))

        # 回收站卡片
        rb_card = self._card(self.inner)
        rb_card.pack(fill="x", padx=16, pady=4)
        rb_row = tk.Frame(rb_card, bg=C.CARD)
        rb_row.pack(fill="x", padx=16, pady=12)
        tk.Label(rb_row, text="  回收站", font=("Microsoft YaHei UI", 11, "bold"),
                 bg=C.CARD, fg=C.TEXT).pack(side="left")
        self.rb_label = tk.Label(rb_row, text="计算中...", font=("Microsoft YaHei UI", 10),
                                  bg=C.CARD, fg=C.TEXT2)
        self.rb_label.pack(side="left", padx=12)
        self.rb_btn = tk.Button(rb_row, text="清空回收站", font=("Microsoft YaHei UI", 9),
                                 bg=C.DANGER, fg="white", relief="flat", padx=12, pady=4,
                                 cursor="hand2", activebackground="#B91C1C",
                                 command=self._empty_rb)
        self.rb_btn.pack(side="right")

        # 清理项目卡片
        items_card = self._card(self.inner)
        items_card.pack(fill="x", padx=16, pady=4)
        hdr = tk.Frame(items_card, bg=C.CARD)
        hdr.pack(fill="x", padx=16, pady=(12, 4))
        tk.Label(hdr, text="清理项目", font=("Microsoft YaHei UI", 11, "bold"),
                 bg=C.CARD, fg=C.TEXT).pack(side="left")
        tk.Button(hdr, text="全选", font=("Microsoft YaHei UI", 8), bg=C.CARD, fg=C.PRIMARY,
                  bd=0, cursor="hand2", command=self._sel_all).pack(side="right", padx=2)
        tk.Button(hdr, text="全不选", font=("Microsoft YaHei UI", 8), bg=C.CARD, fg=C.PRIMARY,
                  bd=0, cursor="hand2", command=self._sel_none).pack(side="right", padx=2)
        self.total_lbl = tk.Label(hdr, text="", font=("Microsoft YaHei UI", 10, "bold"),
                                   bg=C.CARD, fg=C.SUCCESS)
        self.total_lbl.pack(side="right", padx=(0, 12))

        self.rows = []
        for i, item in enumerate(self.items):
            bg = C.CARD if i % 2 == 0 else "#F8FAFC"
            row = tk.Frame(items_card, bg=bg, pady=5)
            row.pack(fill="x", padx=8)
            var = tk.BooleanVar(value=True)
            cb = tk.Checkbutton(row, variable=var, bg=bg, activebackground=bg,
                                 command=self._upd_total)
            cb.pack(side="left")
            # icon circle
            ico = tk.Label(row, text=item.icon, font=("Microsoft YaHei UI", 9, "bold"),
                           bg=C.PRIMARY_LIGHT, fg=C.PRIMARY, width=2, height=1,
                           relief="flat")
            ico.pack(side="left", padx=(4, 8))
            tk.Label(row, text=item.name, font=("Microsoft YaHei UI", 10), bg=bg, fg=C.TEXT,
                     width=20, anchor="w").pack(side="left", padx=(0, 8))
            tk.Label(row, text=item.desc, font=("Microsoft YaHei UI", 8), bg=bg, fg=C.TEXT2,
                     anchor="w").pack(side="left", fill="x", expand=True)
            sz_lbl = tk.Label(row, text="--", font=("Microsoft YaHei UI", 10, "bold"),
                               bg=bg, fg=C.TEXT3, width=10, anchor="e")
            sz_lbl.pack(side="right", padx=(8, 4))
            self.rows.append({"item": item, "var": var, "cb": cb, "sz": sz_lbl, "bg": bg})

        # 系统清理
        sys_card = self._card(self.inner)
        sys_card.pack(fill="x", padx=16, pady=4)
        tk.Label(sys_card, text="系统清理（需管理员权限）", font=("Microsoft YaHei UI", 11, "bold"),
                 bg=C.CARD, fg=C.TEXT).pack(anchor="w", padx=16, pady=(12, 4))
        bf = tk.Frame(sys_card, bg=C.CARD)
        bf.pack(fill="x", padx=16, pady=(0, 12))
        for txt, cmd in [("禁用休眠 (3-5 GB)", self._hibernate),
                          ("DISM 组件清理", self._dism),
                          ("Windows 磁盘清理", self._cleanmgr)]:
            tk.Button(bf, text=txt, font=("Microsoft YaHei UI", 9),
                      bg=C.WARNING_BG, fg=C.WARNING, relief="flat", padx=12, pady=6,
                      cursor="hand2", activebackground="#FDE68A", command=cmd).pack(side="left", padx=(0, 8))
        if not is_admin():
            tk.Button(bf, text="重启为管理员", font=("Microsoft YaHei UI", 9),
                      bg=C.BORDER, fg=C.TEXT2, relief="flat", padx=12, pady=6,
                      cursor="hand2", command=self._ask_admin).pack(side="right")

        # 手动清理
        man_card = self._card(self.inner)
        man_card.pack(fill="x", padx=16, pady=4)
        tk.Label(man_card, text="手动清理提示", font=("Microsoft YaHei UI", 11, "bold"),
                 bg=C.CARD, fg=C.TEXT).pack(anchor="w", padx=16, pady=(12, 4))
        tips = [("微信", "设置 → 通用 → 存储空间 → 清理缓存"),
                ("WPS", "设置 → 清理缓存 / 限制本地缓存大小"),
                ("微信文件", "文件管理 → 打开文件夹 → 删除 Cache 和 Video 旧文件")]
        for name, tip in tips:
            r = tk.Frame(man_card, bg=C.CARD)
            r.pack(fill="x", padx=16, pady=1)
            tk.Label(r, text=name, font=("Microsoft YaHei UI", 9, "bold"),
                     bg=C.CARD, fg=C.PRIMARY, width=10, anchor="w").pack(side="left")
            tk.Label(r, text=tip, font=("Microsoft YaHei UI", 9), bg=C.CARD, fg=C.TEXT2,
                     anchor="w").pack(side="left", fill="x")
        tk.Frame(man_card, bg=C.CARD, height=8).pack()

        # 操作栏
        act_card = self._card(self.inner)
        act_card.pack(fill="x", padx=16, pady=(4, 16))
        af = tk.Frame(act_card, bg=C.CARD)
        af.pack(fill="x", padx=16, pady=12)
        self.scan_btn = tk.Button(af, text="  重新扫描", font=("Microsoft YaHei UI", 10, "bold"),
                                   bg=C.PRIMARY, fg="white", relief="flat", padx=20, pady=8,
                                   cursor="hand2", activebackground=C.PRIMARY_DARK,
                                   command=self.start_scan)
        self.scan_btn.pack(side="left")
        self.clean_btn = tk.Button(af, text="  一键清理选中项", font=("Microsoft YaHei UI", 10, "bold"),
                                    bg=C.DANGER, fg="white", relief="flat", padx=20, pady=8,
                                    cursor="hand2", activebackground="#B91C1C",
                                    command=self.start_clean)
        self.clean_btn.pack(side="left", padx=(12, 0))
        self.status_lbl = tk.Label(af, text="就绪", font=("Microsoft YaHei UI", 9),
                                    bg=C.CARD, fg=C.TEXT2)
        self.status_lbl.pack(side="right")
        self.pbar = ttk.Progressbar(act_card, length=400)
        self.pbar.pack(fill="x", padx=16, pady=(0, 12))

    def _card(self, parent):
        f = tk.Frame(parent, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        return f

    def _sel_all(self):
        for r in self.rows: r["var"].set(True)
        self._upd_total()

    def _sel_none(self):
        for r in self.rows: r["var"].set(False)
        self._upd_total()

    def _upd_total(self):
        t = sum(r["item"].size for r in self.rows if r["var"].get())
        self.total_lbl.config(text=f"已选: {fmt_size(t)}")

    def _set_btn(self, scanning=False, cleaning=False):
        self._scanning = scanning; self._cleaning = cleaning
        st = "disabled" if (scanning or cleaning) else "normal"
        self.scan_btn.config(state=st); self.clean_btn.config(state=st)

    def start_scan(self):
        if self._scanning or self._cleaning: return
        self._set_btn(scanning=True)
        self.pbar["value"] = 0
        self.status_lbl.config(text="扫描中...")
        for r in self.rows: r["sz"].config(text="扫描中...", fg=C.TEXT3)
        self.log("开始扫描缓存项目...", "header")

        def _run():
            for i, r in enumerate(self.rows):
                item = r["item"]
                item.size = sum(dir_size(d) for d in item.dirs)
                self.after(0, lambda i=i, item=item: self._update_row(i, item))
                self.after(0, lambda i=i: self.pbar.configure(value=(i+1)/len(self.rows)*100))
            total = sum(it.size for it in self.items)
            self.after(0, lambda: self._set_btn())
            self.after(0, lambda: self.status_lbl.config(text=f"扫描完成，可清理 {fmt_size(total)}"))
            self.after(0, self._upd_total)
            self.after(0, self._load_rb_size)
            self.after(0, lambda: self.log(f"扫描完成，可清理 {fmt_size(total)}", "success"))
            self.after(0, lambda: self.disk_bar._draw())
        threading.Thread(target=_run, daemon=True).start()

    def _update_row(self, i, item):
        r = self.rows[i]
        if item.size > 0:
            r["sz"].config(text=fmt_size(item.size), fg=C.TEXT)
            r["cb"].config(state="normal")
        else:
            r["sz"].config(text="--", fg=C.TEXT3)
            r["cb"].config(state="disabled"); r["var"].set(False)

    def start_clean(self):
        if self._scanning or self._cleaning: return
        sel = [r for r in self.rows if r["var"].get() and r["item"].size > 0]
        if not sel:
            messagebox.showinfo("提示", "请先勾选要清理的项目"); return
        total = sum(r["item"].size for r in sel)
        if not messagebox.askyesno("确认", f"即将清理 {len(sel)} 个项目，预计释放 {fmt_size(total)}。\n是否继续？"):
            return
        self._set_btn(cleaning=True)
        self.pbar["value"] = 0
        self.status_lbl.config(text="清理中...")
        self.log(f"开始清理 {len(sel)} 个项目...", "header")

        def _run():
            freed = 0
            for i, r in enumerate(sel):
                item = r["item"]
                self.after(0, lambda n=item.name: self.log(f"清理: {n} ..."))
                f = 0
                for d in item.dirs:
                    if item.mode == "dir": f += del_path(d)
                    elif item.mode == "contents": f += del_contents(d)
                    elif item.mode == "pattern": f += del_pattern(d)
                freed += f
                msg = f"  释放 {fmt_size(f)}" if f > 0 else "  无可清理内容"
                self.after(0, lambda m=msg: self.log(m, "success" if "释放" in m else "warning"))
                self.after(0, lambda i=i: self.pbar.configure(value=(i+1)/len(sel)*100))
            self.after(0, lambda: self._set_btn())
            self.after(0, lambda: self.log(f"清理完成！共释放 {fmt_size(freed)}", "header"))
            self.after(0, lambda: self.status_lbl.config(text=f"清理完成，释放 {fmt_size(freed)}"))
            self.after(0, lambda: self.disk_bar._draw())
            self.after(0, lambda: messagebox.showinfo("完成", f"共释放 {fmt_size(freed)}"))
            self.after(500, self.start_scan)
        threading.Thread(target=_run, daemon=True).start()

    def _load_rb_size(self):
        def _run():
            sz = get_recycle_bin_size()
            self.after(0, lambda: self.rb_label.config(text=fmt_size(sz) if sz > 0 else "空"))
        threading.Thread(target=_run, daemon=True).start()

    def _empty_rb(self):
        if messagebox.askyesno("确认", "确定要清空回收站？此操作不可撤销。"):
            if empty_recycle_bin():
                self.log("回收站已清空", "success")
                self.rb_label.config(text="空")
                self.disk_bar._draw()
            else:
                self.log("清空回收站失败", "error")

    def _hibernate(self):
        if not self._check_admin("禁用休眠"): return
        if not messagebox.askyesno("确认", "禁用休眠将删除 hiberfil.sys（约 3-5 GB）。\n确认？"): return
        self.log("正在禁用休眠...", "info")
        def _run():
            r = subprocess.run(["powercfg", "/hibernate", "off"], capture_output=True, text=True, shell=True, creationflags=_NO_WINDOW)
            if r.returncode == 0:
                self.after(0, lambda: self.log("休眠已禁用", "success"))
                self.after(0, lambda: self.disk_bar._draw())
                self.after(500, self.start_scan)
            else:
                self.after(0, lambda: self.log(f"禁用失败: {r.stderr.strip()}", "error"))
        threading.Thread(target=_run, daemon=True).start()

    def _dism(self):
        if not self._check_admin("DISM"): return
        if not messagebox.askyesno("确认", "DISM 组件清理可能需要几分钟。\n确认？"): return
        self.log("正在运行 DISM...", "info")
        def _run():
            try:
                subprocess.run(["Dism.exe", "/online", "/Cleanup-Image", "/StartComponentCleanup"],
                                capture_output=True, timeout=600, creationflags=_NO_WINDOW)
                self.after(0, lambda: self.log("DISM 完成", "success"))
            except: self.after(0, lambda: self.log("DISM 超时或失败", "error"))
            self.after(0, lambda: self.disk_bar._draw())
        threading.Thread(target=_run, daemon=True).start()

    def _cleanmgr(self):
        if not self._check_admin("磁盘清理"): return
        def _run():
            try:
                base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\VolumeCaches"
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
                    i = 0
                    while True:
                        try:
                            n = winreg.EnumKey(k, i)
                            with winreg.OpenKey(k, n, 0, winreg.KEY_WRITE) as sk:
                                winreg.SetValueEx(sk, "StateFlags0001", 0, winreg.REG_DWORD, 2)
                            i += 1
                        except OSError: break
                subprocess.Popen(["cleanmgr", "/sagerun:1"], shell=True, creationflags=_NO_WINDOW)
                self.after(0, lambda: self.log("Windows 磁盘清理已启动", "success"))
            except Exception as e:
                self.after(0, lambda: self.log(f"磁盘清理失败: {e}", "error"))
        threading.Thread(target=_run, daemon=True).start()

    def _check_admin(self, name):
        if not is_admin():
            if messagebox.askyesno("需要管理员", f"{name}需要管理员权限。\n是否以管理员重启？"):
                self._ask_admin()
            return False
        return True

    def _ask_admin(self):
        try:
            ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
            sys.exit(0)
        except: pass


# ============================================================
# 标签页 2：大文件扫描器
# ============================================================
class LargeFileTab(ttk.Frame):
    def __init__(self, master, log_func):
        super().__init__(master)
        self.log = log_func
        self._scanning = False
        self._files = []
        self._build_ui()

    def _build_ui(self):
        # 控制栏
        ctrl = tk.Frame(self, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        ctrl.pack(fill="x", padx=16, pady=(16, 8))
        cf = tk.Frame(ctrl, bg=C.CARD)
        cf.pack(fill="x", padx=16, pady=12)
        tk.Label(cf, text="扫描目录:", font=("Microsoft YaHei UI", 10), bg=C.CARD, fg=C.TEXT).pack(side="left")
        self.dir_var = tk.StringVar(value="C:\\")
        tk.Entry(cf, textvariable=self.dir_var, font=("Microsoft YaHei UI", 9),
                 width=30, relief="solid", bd=1).pack(side="left", padx=(8, 4))
        tk.Button(cf, text="...", font=("Microsoft YaHei UI", 9), bg=C.BORDER, relief="flat",
                  cursor="hand2", command=self._pick_dir, padx=6).pack(side="left")
        tk.Label(cf, text="  大于:", font=("Microsoft YaHei UI", 10), bg=C.CARD, fg=C.TEXT).pack(side="left", padx=(16, 0))
        self.size_var = tk.StringVar(value="100 MB")
        ttk.Combobox(cf, textvariable=self.size_var, width=10, state="readonly",
                      values=["10 MB", "50 MB", "100 MB", "200 MB", "500 MB", "1 GB", "2 GB"]
                      ).pack(side="left", padx=8)
        self.scan_btn = tk.Button(cf, text="开始扫描", font=("Microsoft YaHei UI", 10, "bold"),
                                   bg=C.PRIMARY, fg="white", relief="flat", padx=16, pady=6,
                                   cursor="hand2", activebackground=C.PRIMARY_DARK,
                                   command=self._start_scan)
        self.scan_btn.pack(side="left", padx=(16, 0))
        self.status_lbl = tk.Label(cf, text="", font=("Microsoft YaHei UI", 9), bg=C.CARD, fg=C.TEXT2)
        self.status_lbl.pack(side="right")
        self.pbar = ttk.Progressbar(ctrl)
        self.pbar.pack(fill="x", padx=16, pady=(0, 12))

        # 结果表格
        tree_frame = tk.Frame(self, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        tree_frame.pack(fill="both", padx=16, pady=4, expand=True)

        cols = ("size", "path", "modified")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="extended")
        self.tree.heading("size", text="大小", command=lambda: self._sort("size"))
        self.tree.heading("path", text="文件路径", command=lambda: self._sort("path"))
        self.tree.heading("modified", text="修改时间")
        self.tree.column("size", width=100, anchor="e")
        self.tree.column("path", width=500, anchor="w")
        self.tree.column("modified", width=140, anchor="center")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # 右键菜单
        self.ctx_menu = tk.Menu(self.tree, tearoff=0)
        self.ctx_menu.add_command(label="打开文件位置", command=self._open_location)
        self.ctx_menu.add_command(label="删除选中文件", command=self._delete_files)
        self.tree.bind("<Button-3>", self._show_ctx)

        # 底部操作
        bot = tk.Frame(self, bg=C.BG)
        bot.pack(fill="x", padx=16, pady=(4, 16))
        tk.Button(bot, text="删除选中文件", font=("Microsoft YaHei UI", 10, "bold"),
                  bg=C.DANGER, fg="white", relief="flat", padx=16, pady=6,
                  cursor="hand2", activebackground="#B91C1C",
                  command=self._delete_files).pack(side="left")
        self.result_lbl = tk.Label(bot, text="", font=("Microsoft YaHei UI", 10),
                                    bg=C.BG, fg=C.TEXT2)
        self.result_lbl.pack(side="right")

    def _pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get())
        if d: self.dir_var.set(d)

    def _parse_threshold(self):
        s = self.size_var.get()
        num, unit = s.split()
        mult = {"MB": 1048576, "GB": 1073741824, "KB": 1024}
        return int(float(num) * mult.get(unit, 1048576))

    def _start_scan(self):
        if self._scanning: return
        self._scanning = True
        self.scan_btn.config(state="disabled")
        self.pbar["value"] = 0
        self.tree.delete(*self.tree.get_children())
        self._files = []
        scan_dir = self.dir_var.get()
        threshold = self._parse_threshold()
        self.log(f"扫描大文件: {scan_dir} (> {self.size_var.get()})", "header")

        def _run():
            count = 0
            try:
                for root, dirs, files in os.walk(scan_dir):
                    if self._scanning is None: break
                    for f in files:
                        try:
                            fp = os.path.join(root, f)
                            sz = os.path.getsize(fp)
                            if sz >= threshold:
                                mt = datetime.fromtimestamp(os.path.getmtime(fp)).strftime("%Y-%m-%d %H:%M")
                                self._files.append((sz, fp, mt))
                                self.after(0, lambda sz=sz, fp=fp, mt=mt:
                                           self.tree.insert("", "end", values=(fmt_size(sz), fp, mt)))
                        except: continue
                    count += 1
                    if count % 50 == 0:
                        self.after(0, lambda: self.status_lbl.config(text=f"已扫描 {count} 个目录..."))
            except: pass
            total_size = sum(f[0] for f in self._files)
            self.after(0, lambda: self._scan_done(len(self._files), total_size))
        threading.Thread(target=_run, daemon=True).start()

    def _scan_done(self, count, total_size):
        self._scanning = False
        self.scan_btn.config(state="normal")
        self.status_lbl.config(text=f"完成")
        self.result_lbl.config(text=f"找到 {count} 个大文件，共 {fmt_size(total_size)}")
        self.log(f"大文件扫描完成: {count} 个文件，共 {fmt_size(total_size)}", "success")

    def _sort(self, col):
        items = [(self.tree.set(k, col), k) for k in self.tree.get_children()]
        if col == "size":
            def _to_bytes(s):
                parts = s.split()
                if len(parts) != 2: return 0
                n, u = float(parts[0]), parts[1]
                return n * {"B":1,"KB":1024,"MB":1048576,"GB":1073741824}.get(u,1)
            items.sort(key=lambda x: _to_bytes(x[0]), reverse=True)
        else:
            items.sort(key=lambda x: x[0])
        for i, (_, k) in enumerate(items):
            self.tree.move(k, "", i)

    def _show_ctx(self, e):
        iid = self.tree.identify_row(e.y)
        if iid: self.tree.selection_set(iid); self.ctx_menu.post(e.x_root, e.y_root)

    def _open_location(self):
        sel = self.tree.selection()
        if sel:
            fp = self.tree.set(sel[0], "path")
            subprocess.Popen(f'explorer /select,"{fp}"', shell=True)

    def _delete_files(self):
        sel = self.tree.selection()
        if not sel: return
        files = [self.tree.set(s, "path") for s in sel]
        total = sum(os.path.getsize(f) for f in files if os.path.exists(f))
        if not messagebox.askyesno("确认删除", f"确定删除 {len(files)} 个文件？\n共 {fmt_size(total)}\n\n此操作不可撤销！"):
            return
        deleted = 0
        for f in files:
            try: os.remove(f); deleted += 1
            except: pass
        for s in sel: self.tree.delete(s)
        self.log(f"已删除 {deleted} 个大文件", "success")
        self.result_lbl.config(text=f"已删除 {deleted} 个文件")


# ============================================================
# 标签页 3：磁盘空间分析
# ============================================================
class DiskAnalyzerTab(ttk.Frame):
    def __init__(self, master, log_func):
        super().__init__(master)
        self.log = log_func
        self._scanning = False
        self._build_ui()

    def _build_ui(self):
        ctrl = tk.Frame(self, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        ctrl.pack(fill="x", padx=16, pady=(16, 8))
        cf = tk.Frame(ctrl, bg=C.CARD)
        cf.pack(fill="x", padx=16, pady=12)
        tk.Label(cf, text="分析目录:", font=("Microsoft YaHei UI", 10), bg=C.CARD, fg=C.TEXT).pack(side="left")
        self.dir_var = tk.StringVar(value="C:\\")
        tk.Entry(cf, textvariable=self.dir_var, font=("Microsoft YaHei UI", 9),
                 width=30, relief="solid", bd=1).pack(side="left", padx=(8, 4))
        tk.Button(cf, text="...", font=("Microsoft YaHei UI", 9), bg=C.BORDER, relief="flat",
                  cursor="hand2", command=self._pick_dir, padx=6).pack(side="left")
        self.scan_btn = tk.Button(cf, text="开始分析", font=("Microsoft YaHei UI", 10, "bold"),
                                   bg=C.PRIMARY, fg="white", relief="flat", padx=16, pady=6,
                                   cursor="hand2", activebackground=C.PRIMARY_DARK,
                                   command=self._start_scan)
        self.scan_btn.pack(side="left", padx=(16, 0))
        self.status_lbl = tk.Label(cf, text="", font=("Microsoft YaHei UI", 9), bg=C.CARD, fg=C.TEXT2)
        self.status_lbl.pack(side="right")
        self.pbar = ttk.Progressbar(ctrl)
        self.pbar.pack(fill="x", padx=16, pady=(0, 12))

        # 结果树
        tree_frame = tk.Frame(self, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        tree_frame.pack(fill="both", padx=16, pady=4, expand=True)
        cols = ("size", "pct", "items")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="文件夹", anchor="w")
        self.tree.heading("size", text="大小", anchor="e")
        self.tree.heading("pct", text="占比", anchor="center")
        self.tree.heading("items", text="子项数", anchor="center")
        self.tree.column("#0", width=300)
        self.tree.column("size", width=120, anchor="e")
        self.tree.column("pct", width=80, anchor="center")
        self.tree.column("items", width=80, anchor="center")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.tree.bind("<<TreeviewOpen>>", self._on_expand)

        # 底部
        bot = tk.Frame(self, bg=C.BG)
        bot.pack(fill="x", padx=16, pady=(4, 16))
        self.result_lbl = tk.Label(bot, text='点击 "开始分析" 扫描磁盘空间', font=("Microsoft YaHei UI", 10),
                                    bg=C.BG, fg=C.TEXT2)
        self.result_lbl.pack(side="left")

    def _pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get())
        if d: self.dir_var.set(d)

    def _start_scan(self):
        if self._scanning: return
        self._scanning = True
        self.scan_btn.config(state="disabled")
        self.tree.delete(*self.tree.get_children())
        scan_dir = self.dir_var.get()
        self.log(f"磁盘分析: {scan_dir}", "header")

        def _run():
            items = []
            try:
                with os.scandir(scan_dir) as it:
                    for entry in it:
                        try:
                            if entry.is_dir(follow_symlinks=False):
                                sz = dir_size(entry.path, max_depth=2)
                                n_items = 0
                                try: n_items = len(list(os.scandir(entry.path)))
                                except: pass
                                items.append((entry.name, entry.path, sz, n_items))
                        except: continue
            except: pass
            items.sort(key=lambda x: x[2], reverse=True)
            total = sum(i[2] for i in items) or 1
            for name, path, sz, n_items in items[:50]:
                pct = sz / total * 100
                self.after(0, lambda n=name, p=path, s=sz, pct=pct, ni=n_items:
                           self._add_node("", n, p, s, pct, ni, total))
            self.after(0, lambda: self._scan_done(len(items), total))
        threading.Thread(target=_run, daemon=True).start()

    def _add_node(self, parent, name, path, size, pct, n_items, total):
        iid = self.tree.insert(parent, "end", text=f" {name}",
                                values=(fmt_size(size), f"{pct:.1f}%", n_items),
                                open=False)
        self.tree.set(iid, "#0", path)  # store path in hidden way
        # Store path for expansion
        if not hasattr(self, '_paths'): self._paths = {}
        self._paths[iid] = path

    def _on_expand(self, e):
        iid = self.tree.focus()
        if not iid or not hasattr(self, '_paths'): return
        path = self._paths.get(iid)
        if not path: return
        # Check if already expanded
        children = self.tree.get_children(iid)
        if children and self.tree.item(children[0], "text") != " (展开中...)":
            return
        # Clear placeholder
        for c in children: self.tree.delete(c)
        # Load subdirectories
        try:
            subs = []
            with os.scandir(path) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            sz = dir_size(entry.path, max_depth=1)
                            ni = 0
                            try: ni = len(list(os.scandir(entry.path)))
                            except: pass
                            subs.append((entry.name, entry.path, sz, ni))
                    except: continue
            subs.sort(key=lambda x: x[2], reverse=True)
            total = sum(s[2] for s in subs) or 1
            for name, p, sz, ni in subs[:30]:
                pct = sz / total * 100
                self._add_node(iid, name, p, sz, pct, ni, total)
        except: pass

    def _scan_done(self, count, total):
        self._scanning = False
        self.scan_btn.config(state="normal")
        self.result_lbl.config(text=f"共 {count} 个目录，总大小 {fmt_size(total)}")
        self.log(f"磁盘分析完成: {count} 个目录", "success")


# ============================================================
# 标签页 4：启动项管理
# ============================================================
class StartupTab(ttk.Frame):
    RUN_KEYS = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "HKLM"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run", "HKCU"),
    ]

    def __init__(self, master, log_func):
        super().__init__(master)
        self.log = log_func
        self._items = []
        self._build_ui()
        self.after(300, self._load)

    def _build_ui(self):
        # 说明
        info = tk.Frame(self, bg=C.PRIMARY_LIGHT, highlightbackground=C.PRIMARY, highlightthickness=1)
        info.pack(fill="x", padx=16, pady=(16, 8))
        tk.Label(info, text="  启动项管理：显示开机自动启动的程序。禁用不需要的启动项可以加快开机速度。",
                 font=("Microsoft YaHei UI", 9), bg=C.PRIMARY_LIGHT, fg=C.PRIMARY_DARK).pack(padx=16, pady=10)

        # 表格
        tree_frame = tk.Frame(self, bg=C.CARD, highlightbackground=C.BORDER, highlightthickness=1)
        tree_frame.pack(fill="both", padx=16, pady=4, expand=True)
        cols = ("command", "location", "status")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("#0", text="名称", anchor="w")
        self.tree.heading("command", text="命令/路径", anchor="w")
        self.tree.heading("location", text="来源", anchor="center")
        self.tree.heading("status", text="状态", anchor="center")
        self.tree.column("#0", width=180)
        self.tree.column("command", width=350, anchor="w")
        self.tree.column("location", width=80, anchor="center")
        self.tree.column("status", width=80, anchor="center")

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # 按钮栏
        bf = tk.Frame(self, bg=C.BG)
        bf.pack(fill="x", padx=16, pady=(8, 4))
        tk.Button(bf, text="  刷新列表", font=("Microsoft YaHei UI", 10, "bold"),
                  bg=C.PRIMARY, fg="white", relief="flat", padx=16, pady=6,
                  cursor="hand2", activebackground=C.PRIMARY_DARK,
                  command=self._load).pack(side="left")
        self.disable_btn = tk.Button(bf, text="禁用选中项", font=("Microsoft YaHei UI", 10),
                                      bg=C.DANGER, fg="white", relief="flat", padx=16, pady=6,
                                      cursor="hand2", activebackground="#B91C1C",
                                      command=self._disable)
        self.disable_btn.pack(side="left", padx=(12, 0))
        self.enable_btn = tk.Button(bf, text="启用选中项", font=("Microsoft YaHei UI", 10),
                                     bg=C.SUCCESS, fg="white", relief="flat", padx=16, pady=6,
                                     cursor="hand2", activebackground="#047857",
                                     command=self._enable)
        self.enable_btn.pack(side="left", padx=(12, 0))

        self.status_lbl = tk.Label(bf, text="", font=("Microsoft YaHei UI", 9), bg=C.BG, fg=C.TEXT2)
        self.status_lbl.pack(side="right")

    def _load(self):
        self.tree.delete(*self.tree.get_children())
        self._items = []
        for hive, key_path, loc in self.RUN_KEYS:
            try:
                with winreg.OpenKey(hive, key_path, 0, winreg.KEY_READ) as key:
                    i = 0
                    while True:
                        try:
                            name, value, _ = winreg.EnumValue(key, i)
                            self._items.append({"name": name, "cmd": value, "loc": loc,
                                                 "hive": hive, "key_path": key_path, "enabled": True})
                            self.tree.insert("", "end", text=f" {name}",
                                              values=(value, loc, "启用"))
                            i += 1
                        except OSError: break
            except: continue

        # 读取禁用项（备份在 Disabled 注册表位置）
        for hive, key_path, loc in self.RUN_KEYS:
            disabled_path = key_path.replace("\\Run", "\\RunDisabled")
            try:
                with winreg.OpenKey(hive, disabled_path, 0, winreg.KEY_READ) as key:
                    i = 0
                    while True:
                        try:
                            name, value, _ = winreg.EnumValue(key, i)
                            self._items.append({"name": name, "cmd": value, "loc": loc,
                                                 "hive": hive, "key_path": disabled_path, "enabled": False})
                            self.tree.insert("", "end", text=f" {name}",
                                              values=(value, loc, "已禁用"), tags=("disabled",))
                            i += 1
                        except OSError: break
            except: continue

        self.tree.tag_configure("disabled", foreground=C.TEXT3)
        self.status_lbl.config(text=f"共 {len(self._items)} 个启动项")
        self.log(f"启动项加载完成: {len(self._items)} 个", "info")

    def _get_selected_item(self):
        sel = self.tree.selection()
        if not sel: return None
        name = self.tree.item(sel[0], "text").strip()
        for item in self._items:
            if item["name"] == name:
                return item
        return None

    def _disable(self):
        item = self._get_selected_item()
        if not item:
            messagebox.showinfo("提示", "请先选择一个启动项"); return
        if not item["enabled"]:
            messagebox.showinfo("提示", "该项已经被禁用"); return
        if not messagebox.askyesno("确认禁用", f"确定要禁用启动项 \"{item['name']}\"？"):
            return
        try:
            # 从 Run 删除，保存到 RunDisabled
            run_key = item["key_path"]
            disabled_key = run_key.replace("\\Run", "\\RunDisabled")
            with winreg.OpenKey(item["hive"], run_key, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
                winreg.DeleteValue(k, item["name"])
            with winreg.OpenKey(item["hive"], disabled_key, 0, winreg.KEY_WRITE) as k:
                winreg.SetValueEx(k, item["name"], 0, winreg.REG_SZ, item["cmd"])
            self.log(f"已禁用启动项: {item['name']}", "success")
            self._load()
        except Exception as e:
            self.log(f"禁用失败: {e}", "error")
            messagebox.showerror("错误", f"禁用失败: {e}")

    def _enable(self):
        item = self._get_selected_item()
        if not item:
            messagebox.showinfo("提示", "请先选择一个启动项"); return
        if item["enabled"]:
            messagebox.showinfo("提示", "该项已经是启用状态"); return
        if not messagebox.askyesno("确认启用", f"确定要启用启动项 \"{item['name']}\"？"):
            return
        try:
            disabled_key = item["key_path"]
            run_key = disabled_key.replace("\\RunDisabled", "\\Run")
            with winreg.OpenKey(item["hive"], disabled_key, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
                winreg.DeleteValue(k, item["name"])
            with winreg.OpenKey(item["hive"], run_key, 0, winreg.KEY_WRITE) as k:
                winreg.SetValueEx(k, item["name"], 0, winreg.REG_SZ, item["cmd"])
            self.log(f"已启用启动项: {item['name']}", "success")
            self._load()
        except Exception as e:
            self.log(f"启用失败: {e}", "error")
            messagebox.showerror("错误", f"启用失败: {e}")


# ============================================================
# 主应用
# ============================================================
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} v{APP_VERSION}")
        self.geometry("860x880")
        self.configure(bg=C.BG)
        self.resizable(True, True)
        self.minsize(720, 700)

        try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except: pass

        self._setup_styles()
        self._build_ui()

    def _setup_styles(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("TNotebook", background=C.BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=C.TAB_BG, foreground=C.TEXT,
                     font=("Microsoft YaHei UI", 10, "bold"), padding=(20, 10))
        s.map("TNotebook.Tab",
               background=[("selected", C.TAB_ACTIVE)],
               foreground=[("selected", C.PRIMARY)])
        s.configure("Treeview", font=("Microsoft YaHei UI", 9), rowheight=28,
                     background=C.CARD, fieldbackground=C.CARD, borderwidth=0)
        s.configure("Treeview.Heading", font=("Microsoft YaHei UI", 9, "bold"),
                     background=C.BG, foreground=C.TEXT)
        s.map("Treeview", background=[("selected", C.TREE_SEL_BG)],
               foreground=[("selected", C.TEXT)])
        s.configure("TProgressbar", troughcolor=C.BORDER, background=C.PRIMARY,
                     thickness=6)

    def _build_ui(self):
        # Header
        header = tk.Frame(self, bg=C.HEADER, height=56)
        header.pack(fill="x")
        header.pack_propagate(False)
        hf = tk.Frame(header, bg=C.HEADER)
        hf.pack(fill="x", padx=20, pady=10)
        tk.Label(hf, text=f"  {APP_TITLE}", font=("Microsoft YaHei UI", 16, "bold"),
                 bg=C.HEADER, fg="white").pack(side="left")
        tk.Label(hf, text=f"v{APP_VERSION}", font=("Microsoft YaHei UI", 9),
                 bg=C.HEADER, fg="#93C5FD").pack(side="left", padx=(8, 0), pady=(4, 0))
        adm = "管理员模式" if is_admin() else "普通模式"
        adm_c = "#86EFAC" if is_admin() else "#FDE68A"
        tk.Label(hf, text=adm, font=("Microsoft YaHei UI", 9),
                 bg=C.HEADER, fg=adm_c).pack(side="right")

        # Notebook
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=0, pady=0)

        # 日志函数
        self.log_text = None
        def log_func(msg, level="info"):
            if self.log_text:
                ts = datetime.now().strftime("%H:%M:%S")
                self.log_text.config(state="normal")
                self.log_text.insert("end", f"[{ts}] {msg}\n", level)
                self.log_text.see("end")
                self.log_text.config(state="disabled")

        # 标签页
        self.cache_tab = CacheTab(self.notebook, log_func)
        self.large_tab = LargeFileTab(self.notebook, log_func)
        self.disk_tab = DiskAnalyzerTab(self.notebook, log_func)
        self.startup_tab = StartupTab(self.notebook, log_func)

        self.notebook.add(self.cache_tab, text="  缓存清理  ")
        self.notebook.add(self.large_tab, text="  大文件扫描  ")
        self.notebook.add(self.disk_tab, text="  磁盘分析  ")
        self.notebook.add(self.startup_tab, text="  启动项管理  ")

        # 日志面板
        log_frame = tk.Frame(self, bg=C.CARD, height=140, highlightbackground=C.BORDER, highlightthickness=1)
        log_frame.pack(fill="x", padx=0, pady=0)
        log_frame.pack_propagate(False)
        tk.Label(log_frame, text=" 操作日志", font=("Microsoft YaHei UI", 9, "bold"),
                 bg=C.CARD, fg=C.TEXT2).pack(anchor="w", padx=12, pady=(6, 0))
        self.log_text = scrolledtext.ScrolledText(log_frame, height=5, font=("Consolas", 9),
                                                    bg="#1E293B", fg="#CBD5E1",
                                                    insertbackground="white", relief="flat", bd=0)
        self.log_text.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.log_text.tag_configure("success", foreground="#4ADE80")
        self.log_text.tag_configure("warning", foreground="#FBBF24")
        self.log_text.tag_configure("error", foreground="#F87171")
        self.log_text.tag_configure("info", foreground="#CBD5E1")
        self.log_text.tag_configure("header", foreground="#60A5FA", font=("Consolas", 9, "bold"))

        # 启动时自动扫描缓存
        self.after(500, self.cache_tab.start_scan)


# ============================================================
# 入口
# ============================================================
def main():
    try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except: pass
    app = App()
    app.mainloop()

if __name__ == "__main__":
    main()
