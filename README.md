# C 盘清理工具 / C Drive Cleaner

C 盘红了，删什么都不知道。之前每次 C 盘满了都是手动去 AppData 里翻文件夹，删错了怕系统崩，删少了没效果。网上的清理软件要么广告多，要么要会员，要么偷偷装别的东西。所以自己写了一个，专门针对 Windows C 盘清理。

C drive is full, and you don't know what to delete. Every time it fills up, you manually dig through AppData folders — scared to delete the wrong thing, deleting too little has no effect. Online cleaners are full of ads, require subscriptions, or sneakily install other software. So I wrote my own, specifically for Windows C drive cleanup.

---

## 功能 / Features

**缓存清理 / Cache Cleanup**: 自动扫描 15 类缓存和临时文件，包括 Edge/Quark/Brave 浏览器缓存、npm 缓存、Windows 临时文件、Office 字体缓存、Adobe 缓存、bilibili/百度网盘/Windsurf 缓存等。勾选要清理的项目，一键释放空间。回收站也可以一键清空。

Auto-scans 15 types of cache and temp files: Edge/Quark/Brave browser cache, npm cache, Windows temp, Office font cache, Adobe cache, bilibili/Baidu Netdisk/Windsurf cache, and more. Check what to clean, one-click free space. Recycle bin can be emptied with one click.

**大文件扫描 / Large File Scanner**: 指定目录和大小阈值（10MB/50MB/100MB/1GB 等），扫描出所有超过阈值的文件，按大小排序。可以直接删除不需要的大文件。

Specify directory and size threshold (10MB/50MB/100MB/1GB etc.), scan for all files exceeding it, sorted by size. Delete unwanted large files directly.

**磁盘空间分析 / Disk Space Analyzer**: 树形展示各文件夹占用大小和占比，点击展开查看子目录详情。快速定位哪些文件夹在吃空间。

Tree view showing folder sizes and percentages. Click to expand subdirectories. Quickly find which folders are eating your space.

**启动项管理 / Startup Manager**: 列出所有开机自启的程序，一键禁用不需要的启动项，加快开机速度。支持重新启用。

List all auto-start programs, disable unnecessary ones to speed up boot time. Re-enable anytime.

## 优势 / Why This Tool

**安全 / Safe**: 只清理缓存和临时文件，不会删除用户的文档、照片、代码。清理后应用会自动重建缓存，不影响正常使用。

Only cleans caches and temp files. Never deletes your documents, photos, or code. Apps automatically rebuild their caches after cleaning.

**有针对性 / Targeted**: 不是通用清理工具，而是专门针对常见的 Windows 缓存位置。Edge、Quark、npm、WPS、bilibili、百度网盘这些国内常用软件的缓存路径都内置了。

Not a generic cleaner — specifically targets common Windows cache locations. Cache paths for popular Chinese software (Edge, Quark, npm, WPS, bilibili, Baidu Netdisk) are built in.

**不需要联网 / Offline**: 纯本地工具，不上传任何数据，不联网。Purely local tool. No data upload, no internet needed.

**免费 / Free**: 没有会员，没有广告，没有限制。No subscriptions, no ads, no limits.

## 安装 / Installation

从 [Releases](../../releases) 下载压缩包，解压后双击 `C盘清理工具.exe` 即可。

Download from [Releases](../../releases), extract and double-click `C盘清理工具.exe`.

源码运行 / Run from source:

```bash
python cleanup_c_drive.py
```

## 系统要求 / Requirements

- Windows 10/11
- 部分功能需要管理员权限，程序会自动请求 / Some features require admin privileges (auto-prompted)

## 技术栈 / Tech Stack

- Python 3
- tkinter（系统自带 GUI 库） / Built-in GUI library
- PyInstaller 打包 / Packaging

## 联系方式 / Contact

- GitHub: [zhexatu-bot](https://github.com/zhexatu-bot)
- WeChat: matlabpython888
