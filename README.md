# SnapSeek

本地、离线优先的 Windows 以图搜图桌面工具：用 OpenCLIP 抽取图片向量，Faiss 建立本地索引，SQLite 保存元数据，PySide6 拖拽式界面。

## 功能

- 递归扫描本地图片（jpg / jpeg / png / webp / bmp / tif / tiff / heic / heif / avif）
- OpenCLIP 提取向量 + Faiss 检索 + SQLite 元数据，支持增量扫描
- 选择图片、拖到窗口任意位置、或截图后 `Ctrl+V` 以图搜图
- 结果缩略图、文件名、相似度、路径；悬停大图预览；单张/多选导出；双击定位文件
- 图库管理：查看已扫描文件夹、按文件夹清理记录（不删原文件）
- 批量图片处理：裁剪、0–359° 旋转、水平/垂直翻转
- 轻量离线会员制：免费版每天搜图 3 次、批量保存 10 张；会员版不限（授权码见下）
- 系统托盘驻留、模型内存休眠、扫描后可选自动关机、毛玻璃窗口

## 目录结构

```
src/
  __main__.py                       入口 → snapseek.ui.main_window.main()
  snapseek/
    config.py                       路径、模型、扩展名
    license_manager.py              离线授权码 (HMAC-SHA256, SS1- 前缀)
    database.py  scanner.py  embedding.py  faiss_index.py  search.py  services.py
    batch_processor.py  image_support.py  diagnostics.py  utils.py
    ui/main_window.py  ui/batch_processor_window.py  ui/membership_dialog.py
    ui/glass_effect.py  ui/image_loader.py
tools/make_license.py               生成授权码
assets/                             图标
```

## 运行（开发）

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
$env:PYTHONPATH = "$PWD\src"
python -m snapseek
```

OpenCLIP 视觉权重默认放在 `_internal/models/open_clip_visual.safetensors`（打包版）或由
`SNAPSEEK_OPENCLIP_MODEL` / `SNAPSEEK_OPENCLIP_PRETRAINED` 指定。

## 授权码

```powershell
python tools/make_license.py --name "Your Name" --expires 2099-12-31 --device "*"
```

- `--device "*"` 表示不绑定机器；填设备码则仅该机器可用（设备码在「会员中心」复制）
- 格式：`SS1-<base64url(payload)>.<base64url(HMAC-SHA256(secret, canonical_json))>`
- 在软件「会员中心」粘贴激活，或保存为 `.lic`/`.json`/`.txt` 导入

## 许可证

[MIT](LICENSE)
