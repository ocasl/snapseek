from __future__ import annotations
import logging, shutil, sys
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from PySide6.QtCore import QPoint, QRect, QRectF, QProcess, QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QGuiApplication, QIcon, QKeySequence, QLinearGradient, QPainter, QPen, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QAbstractItemView, QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout, QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QProgressBar, QScrollArea, QTableWidget, QTableWidgetItem, QSystemTrayIcon, QSizePolicy, QVBoxLayout, QWidget

from .. import config
from ..diagnostics import install_diagnostics, install_qt_message_logging
from ..license_manager import LicenseError, LicenseManager
from ..search import SearchResult
from ..services import AppServices
from ..utils import format_score, is_supported_image, open_in_explorer, resource_path
from .batch_processor_window import BatchProcessorWindow
from .glass_effect import enable_frosted_window
from .image_loader import load_image_pixmap
from .membership_dialog import MembershipDialog; RESULT_LIMIT = 20; MODEL_IDLE_TIMEOUT_MS = 120_000; SHUTDOWN_DELAY_SECONDS = 60; INSTANCE_SERVER_NAME = "SnapSeek_SnapSeek_2026"; LOGGER = logging.getLogger("snapseek.ui")
def _supported_image_from_mime(mime_data) -> "Path | None":
    if not mime_data.hasUrls():
        return None
    for url in mime_data.urls():
        if not url.isLocalFile():
            continue
        path = Path(url.toLocalFile())
        if not is_supported_image(path):
            pass
    
    return path

class GlassButton(QPushButton):
    def __init__(self, text: "str"="", parent: "QWidget | None"=None):
        super().__init__(text, parent); self.setCursor(Qt.PointingHandCursor)
    
    def sizeHint(self) -> "QSize":
        text_width = self.fontMetrics().horizontalAdvance(self.text())
        if self.objectName() == "sideTileButton":
            return QSize(96, 96)
        elif self.objectName() == "sideButton":
            return QSize(max(180, text_width + 46), 44)
        elif self.objectName() == "smallButton":
            return QSize(max(92, text_width + 32), 36)
        
        return QSize(max(110, text_width + 36), 38)
    
    def minimumSizeHint(self) -> "QSize":
        return self.sizeHint()
    
    def paintEvent(self, event) -> "None":
        painter = QPainter(self); painter.setRenderHint(QPainter.Antialiasing); rect = QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2)
        if self.isDown():
            rect = rect.adjusted(1.4, 1.6, -1.4, -0.6)
        is_tile = self.objectName() == "sideTileButton"; radius = 9
        
        if self.isDown():
            top = QColor(255, 207, 166, 214)
            bottom = QColor(255, 232, 210, 154)
        
        elif self.underMouse() and self.isEnabled():
            top = QColor(255, 255, 255, 220)
            bottom = QColor(224, 239, 245, 174)
        elif self.isEnabled():
            top = QColor(255, 255, 255, 166)
            bottom = QColor(224, 237, 243, 106)
        else:
            top = QColor(235, 240, 242, 110)
            bottom = QColor(218, 228, 232, 84)
        
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft()); gradient.setColorAt(0.0, top); gradient.setColorAt(0.52, QColor(255, 255, 255, 72))
        
        gradient.setColorAt(1.0, bottom); painter.setPen(QPen(QColor(255, 255, 255, 180), 1.2)); painter.setBrush(gradient); painter.drawRoundedRect(rect, radius, radius)
        
        painter.setPen(QPen(QColor(139, 164, 177, 120), 1.1))
        
        painter.setBrush(Qt.NoBrush)
        
        painter.drawRoundedRect(rect.adjusted(0.8, 0.8, -0.8, -0.8), radius - 1, radius - 1); painter.setPen(QPen(QColor(255, 255, 255, 160), 1.0))
        
        painter.drawLine(rect.left() + 12, rect.top() + 6, rect.right() - 12, rect.top() + 6); text_margin = 10
        
        text_rect = self.rect().adjusted(text_margin, 0, -text_margin, 0)
        if self.isDown():
            text_rect = text_rect.adjusted(0, 1, 0, 1)
        
        alignment = Qt.AlignCenter if is_tile else Qt.AlignVCenter | Qt.AlignCenter
        
        painter.setPen(QColor(QColor(139, 151, 157) if self.isEnabled() else 38, 52, 59))
        
        painter.drawText(text_rect, alignment, self.text())

class ScanWorker(QThread):
    progress = Signal(int, int, str, str); completed = Signal(dict); failed = Signal(str)
    def __init__(self, services: "AppServices", folder: "str"):
        super().__init__(); self.services = services; self.folder = folder
    
    def run(self) -> "None":
        try:
            result = self.services.scanner.scan_folder(self.folder, progress=self.progress.emit)
            self.completed.emit(result)
        except:
            pass

class CleanFoldersWorker(QThread):
    completed = Signal(dict); failed = Signal(str)
    def __init__(self, services: "AppServices", folders: "list[str]"):
        super().__init__(); self.services = services; self.folders = folders
    
    def run(self) -> "None":
        try:
            removed = 0
            for folder in self.folders:
                removed += self.services.db.delete_under(Path(folder))
            indexed = self.services.vector_index.build(self.services.embedder.model_key)["count"]
            self.completed.emit({"removed": removed, "indexed": indexed, "folders": len(self.folders)})
        except:
            pass

class ImageSearchWorker(QThread):
    completed = Signal(list); failed = Signal(str)
    def __init__(self, services: "AppServices", image_path: "str", limit: "int"=RESULT_LIMIT):
        super().__init__(); self.services = services; self.image_path = image_path; self.limit = limit
    
    def run(self) -> "None":
        try:
            results = self.services.search.search_by_image(self.image_path, limit=self.limit)
            self.completed.emit(results)
        except:
            pass

class ModelWarmupWorker(QThread):
    ready = Signal(float, str); failed = Signal(str)
    def __init__(self, services: "AppServices"):
        super().__init__(); self.services = services
    
    def run(self) -> "None":
        started = perf_counter()
        try:
            self.services.embedder.load()
            self.services.vector_index.load_or_build(self.services.embedder.model_key)
            self.ready.emit(perf_counter() - started, self.services.embedder.device_name)
        except:
            pass

class DropImageBox(QFrame):
    def __init__(self):
        super().StyledPanel(); self.setMinimumHeight(108); self.setFrameShape(QFrame.StyledPanel); self.setObjectName("dropBox"); layout = QVBoxLayout(self); layout.setContentsMargins(12, 12, 12, 12)
        
        layout.setSpacing(7)
        
        self.preview = QLabel(); self.preview.setObjectName("dropPreview"); self.preview.setFixedSize(92, 68)
        
        self.preview.setAlignment(Qt.AlignCenter); self.preview.setVisible(False); self.label = QLabel("拖拽图片或 Ctrl+V 粘贴截图")
        
        self.label.setObjectName("dropFileName")
        
        self.label.setAlignment(Qt.AlignCenter); self.label.setWordWrap(True); layout.addWidget(self.preview, 0, Qt.AlignCenter)
        
        layout.addWidget(self.label)
    
    def set_image_path(self, path: "str | Path") -> "None":
        image_path = Path(path); pixmap = load_image_pixmap(image_path, (368, 272))
        if pixmap.isNull():
            self.preview.clear()
            self.preview.setVisible(False)
            self.label.setText(image_path.name)
            return None
        
        self.preview.setPixmap(pixmap.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)); self.preview.setVisible(True)
        
        self.label.setText(image_path.name)

class HoverImageLabel(QLabel):
    previewRequested = Signal(str, QRect); previewDismissed = Signal()
    def __init__(self, image_path: "str", parent: "QWidget | None"=None):
        super().__init__(parent); self.image_path = image_path; self.setCursor(Qt.PointingHandCursor)
    
    def enterEvent(self, event) -> "None":
        anchor = QRect(self.mapToGlobal(QPoint(0, 0)), self.size()); self.previewRequested.emit(self.image_path, anchor); super().enterEvent(event)
    
    def leaveEvent(self, event) -> "None":
        self.previewDismissed.emit(); super().leaveEvent(event)

class ImagePreviewPopup(QFrame):
    def __init__(self, parent: "QWidget | None"=None):
        super().NoDropShadowWindowHint(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint); self.setObjectName("imagePreviewPopup"); self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True); self.setAttribute(Qt.WA_TranslucentBackground, True); layout = QVBoxLayout(self)
        
        layout.setContentsMargins(10, 10, 10, 10); self.image_label = QLabel(); self.image_label.setObjectName("imagePreviewLarge"); self.image_label.setAlignment(Qt.AlignCenter)
        
        layout.addWidget(self.image_label)
        
        self.setStyleSheet("\n            QFrame#imagePreviewPopup {\n                background: rgba(239, 247, 250, 232);\n                border: 1px solid rgba(255, 255, 255, 230);\n                border-radius: 8px;\n            }\n            QLabel#imagePreviewLarge {\n                background: rgba(255, 255, 255, 110);\n                border: 1px solid rgba(167, 187, 198, 130);\n                border-radius: 6px;\n            }\n            ")
    
    def show_image(self, path: "str", anchor: "QRect") -> "None":
        if not QGuiApplication.screenAt(anchor.center()):
            QGuiApplication.screenAt(anchor.center())
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            return None
        available = screen.availableGeometry(); max_width = max(320, min(720, int(available.width() * 0.46))); max_height = max(300, min(760, int(available.height() * 0.72)))
        
        pixmap = load_image_pixmap(path, (max_width, max_height))
        
        if pixmap.isNull():
            self.hide()
            return None
        longest = max(pixmap.width(), pixmap.height())
        if 0 < longest < 360:
            target = min(360, longest * 3)
            pixmap = pixmap.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        
        self.image_label.setFixedSize(pixmap.size())
        
        self.image_label.setPixmap(pixmap)
        
        self.adjustSize()
        
        x = anchor.right() + 14
        if x + self.width() > available.right():
            x = anchor.left() - self.width() - 14
        
        x = max(available.left() + 8, min(x, available.right() - self.width() - 8))
        
        y = anchor.center().y() - self.height() // 2
        
        y = max(available.top() + 8, min(y, available.bottom() - self.height() - 8)); self.move(x, y); self.show(); self.raise_()

class ResultCard(QFrame):
    exportRequested = Signal(str); openRequested = Signal(str); selectionChanged = Signal(str, bool)
    def __init__(self, result: "SearchResult"):
        super().setMinimumWidth(); self.result = result; self.setObjectName("resultCard"); self.setMinimumHeight(178); self.setMinimumWidth(0); self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        
        layout = QHBoxLayout(self); layout.setContentsMargins(12, 12, 12, 12); layout.setSpacing(12); thumb = HoverImageLabel(result.path)
        
        thumb.setFixedSize(132, 132); thumb.setAlignment(Qt.AlignCenter); thumb.setObjectName("thumb"); pixmap = load_image_pixmap(result.path, (528, 528))
        
        self.preview_popup = ImagePreviewPopup(self)
        
        thumb.previewRequested.connect(self.preview_popup.show_image); thumb.previewDismissed.connect(self.preview_popup.hide); info_layout = QVBoxLayout(); info_layout.setSpacing(6)
        
        self.file_name_label = QLabel(result.file_name)
        
        self.file_name_label.setObjectName("fileName"); self.file_name_label.setMinimumWidth(0)
        
        self.file_name_label.setWordWrap(True); self.file_name_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard); self.file_name_label.setFocusPolicy(Qt.ClickFocus)
        
        self.file_name_label.setCursor(Qt.IBeamCursor); self.select_check = QCheckBox("选择"); self.select_check.setObjectName("resultSelect"); self.select_check.toggled.connect(self._on_selection_toggled)
        
        title_row = QHBoxLayout()
        
        title_row.setContentsMargins(0, 0, 0, 0); title_row.addWidget(self.file_name_label, 1); title_row.addWidget(self.select_check, 0, Qt.AlignTop)
        
        score = QLabel(f"相似度 {format_score(result.score)}"); score.setObjectName("score"); path = QLabel(result.path); path.setObjectName("path"); path.setMinimumWidth(0)
        
        path.setWordWrap(True)
        
        actions = QHBoxLayout(); export_btn = GlassButton("导出图片"); export_btn.setObjectName("smallButton"); export_btn.setMinimumSize(export_btn.minimumSizeHint()); export_btn.clicked.connect((lambda: self.exportRequested.emit(result.path)))
        
        open_btn = GlassButton("打开位置")
        
        open_btn.setObjectName("smallButton")
        
        open_btn.setMinimumSize(open_btn.minimumSizeHint()); open_btn.clicked.connect((lambda: self.openRequested.emit(result.path))); actions.addWidget(export_btn)
        
        actions.addWidget(open_btn); actions.addStretch(1); info_layout.addLayout(title_row); info_layout.addWidget(score); info_layout.addWidget(path); info_layout.addStretch(1)
        
        info_layout.addLayout(actions)
        
        layout.addWidget(thumb); layout.addLayout(info_layout, 1)
    
    def mouseDoubleClickEvent(self, event) -> "None":
        self.openRequested.emit(self.result.path); super().mouseDoubleClickEvent(event)
    
    def set_selected(self, selected: "bool") -> "None":
        self.select_check.setChecked(selected)
    
    def is_selected(self) -> "bool":
        return self.select_check.isChecked()
    
    def _on_selection_toggled(self, selected: "bool") -> "None":
        self.setProperty("selected", selected); self.style().unpolish(self); self.style().polish(self); self.update(); self.selectionChanged.emit(self.result.path, selected)

class ResultsGrid(QScrollArea):
    exportRequested = Signal(str); openRequested = Signal(str); selectionChanged = Signal(int)
    def __init__(self):
        super().ScrollBarAlwaysOff(); self.setWidgetResizable(True); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setObjectName("resultsScroll"); self._cards = []; self._bulk_selecting = False; self._container = QWidget()
        
        self._container.setObjectName("resultsContainer"); self._grid = QGridLayout(self._container); self._grid.setContentsMargins(0, 0, 0, 0)
        
        self._grid.setHorizontalSpacing(12); self._grid.setVerticalSpacing(12); self._grid.setAlignment(Qt.AlignTop)
        
        self.setWidget(self._container)
    
    def set_results(self, results: "list[SearchResult]") -> "None":
        self.clear(); result = None; self._cards = [ResultCard(result) for result in results]
        for card in self._cards:
            card.exportRequested.connect(self.exportRequested)
            card.openRequested.connect(self.openRequested)
            card.selectionChanged.connect(self._on_card_selection_changed)
        
        self._relayout()
        
        result = None
    
    def clear(self) -> "None":
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is None:
                widget.deleteLater()
        self._cards = []; self.selectionChanged.emit(0)
    
    def selected_paths(self) -> "list[str]":
        card = None
        return [card.result.path for card in self._cards if not card.is_selected()]
        
        card = None
    
    def selection_count(self) -> "int":
        return sum(card.is_selected() for card in self._cards)
    
    def result_count(self) -> "int":
        return len(self._cards)
    
    def set_all_selected(self, selected: "bool") -> "None":
        self._bulk_selecting = True
        try:
            for card in self._cards:
                card.set_selected(selected)
            self._bulk_selecting = False
            self.selectionChanged.emit(self.selection_count())
        except:
            self._bulk_selecting = False
    
    def _on_card_selection_changed(self, path: "str", selected: "bool") -> "None":
        if not self._bulk_selecting:
            self.selectionChanged.emit(self.selection_count())
            return None
    
    def resizeEvent(self, event) -> "None":
        super().resizeEvent(event); self._relayout()
    
    def _relayout(self) -> "None":
        while self._grid.count():
            item = self._grid.takeAt(0)
            widget = item.widget()
            if widget is None and widget not in self._cards:
                widget.deleteLater()
        if not self._cards:
            placeholder = QLabel("暂无结果")
            placeholder.setAlignment(Qt.AlignCenter)
            placeholder.setObjectName("placeholder")
            self._grid.addWidget(placeholder, 0, 0)
            return None
        
        columns = 1
        
        for index, card in enumerate(self._cards):
            self._grid.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            self._grid.setColumnStretch(column, 1)

class GalleryManagerDialog(QDialog):
    def __init__(self, folders: "list[dict[str, object]]", parent: "QWidget | None"=None):
        super().setWindowTitle(parent); self._folders = folders; self._selected = []; enable_frosted_window(self, translucent_client=False); self.setWindowTitle("图库管理"); self.resize(840, 560); layout = QVBoxLayout(self); layout.setContentsMargins(16, 16, 16, 16); layout.setSpacing(10)
        
        title = QLabel("图库管理"); title.setObjectName("dialogTitle"); hint = QLabel("选择要从图库记录中清理的文件夹。这里只清理数据库和索引，不会删除原文件。"); hint.setObjectName("muted"); hint.setWordWrap(True)
        
        self.filter_input = QLineEdit(); self.filter_input.setPlaceholderText("输入路径关键词筛选"); self.filter_input.textChanged.connect(self.apply_filter)
        
        self.table = QTableWidget(0, 3)
        
        self.table.setHorizontalHeaderLabels(["图片数", "状态", "文件夹"]); self.table.setSelectionBehavior(QAbstractItemView.SelectRows); self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        
        self.table.verticalHeader().setVisible(False)
        
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents); self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch); self.table.setSortingEnabled(True); self.populate(); actions = QHBoxLayout()
        
        refresh_hint = QLabel(f"共 {len(folders)} 个可清理路径"); refresh_hint.setObjectName("muted"); actions.addWidget(refresh_hint); actions.addStretch(1)
        
        clean_btn = GlassButton("清理选中"); clean_btn.setObjectName("smallButton")
        
        clean_btn.clicked.connect(self.accept_selection); close_btn = GlassButton("关闭"); close_btn.setObjectName("smallButton"); close_btn.clicked.connect(self.reject); actions.addWidget(clean_btn); actions.addWidget(close_btn)
        
        layout.addWidget(title); layout.addWidget(hint); layout.addWidget(self.filter_input); layout.addWidget(self.table, 1); layout.addLayout(actions)
    
    def populate(self) -> "None":
        self.table.setSortingEnabled(False); self.table.setRowCount(len(self._folders))
        for row, folder in enumerate(self._folders):
            count = int(folder["count"])
            path = str(folder["path"])
            exists = bool(folder["exists"])
            count_item = QTableWidgetItem()
            count_item.setData(Qt.DisplayRole, count)
            count_item.setData(Qt.UserRole, count)
            status_item = QTableWidgetItem("已丢失")
            path_item = QTableWidgetItem(path)
            path_item.setData(Qt.UserRole, path)
            self.table.setItem(row, 0, count_item)
            self.table.setItem(row, 1, status_item)
            self.table.setItem(row, 2, path_item)
        
        self.table.setSortingEnabled(True); self.table.sortItems(0, Qt.DescendingOrder)
    
    def apply_filter(self, text: "str") -> "None":
        needle = text.strip().lower()
        for row in range(self.table.rowCount()):
            path_item = self.table.item(row, 2)
            path = ""
            self.table.setRowHidden(row, bool(needle) and needle not in path)
    
    def accept_selection(self) -> "None":
        rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()}); selected = []
        for row in rows:
            if self.table.isRowHidden(row):
                continue
            item = self.table.item(row, 2)
            if not item:
                continue
            elif not item.data(Qt.UserRole):
                item.data(Qt.UserRole)
            selected.append(item.text())
        if not selected:
            QMessageBox.information(self, "图库管理", "请先选中要清理的文件夹。")
            return None
        self._selected = selected; self.accept(); index = None
    
    def selected_folders(self) -> "list[str]":
        return self._selected

class MainWindow(QMainWindow):
    def __init__(self):
        super().license_manager(); self.services = AppServices(); self.license_manager = LicenseManager(); self.settings = QSettings("SnapSeek", "SnapSeek"); saved_export_dir = str(self.settings.value("export/last_directory", "") or "").strip()
        
        self.export_dir = None; self.current_folder = None; self.scan_worker = None; self.search_worker = None; self.clean_worker = None; self.warmup_worker = None; self.pending_search_path = None; self.toolbox_window = None; self.membership_dialog = None; self.tray_icon = None
        
        self._force_exit = False; self._drag_status_before = None; self.model_idle_timer = QTimer(self); self.model_idle_timer.setSingleShot(True); self.model_idle_timer.setInterval(MODEL_IDLE_TIMEOUT_MS)
        
        self.model_idle_timer.timeout.connect(self._release_idle_model); enable_frosted_window(self); self.setWindowTitle(config.APP_NAME); self.setWindowIcon(QIcon(str(resource_path("assets/snapseek_icon.ico"))))
        
        self.setAcceptDrops(True)
        
        self.resize(1180, 760)
        
        self.setMinimumSize(920, 620)
        
        self.setFocusPolicy(Qt.StrongFocus); self._build_ui(); self._apply_style(); self._setup_system_tray(); self.paste_shortcut = QShortcut(QKeySequence("Ctrl+V"), self)
        
        self.paste_shortcut.activated.connect(self.search_from_clipboard); self._refresh_stats(); QTimer.singleShot(350, self.start_model_warmup)
    
    def _build_ui(self) -> "None":
        self.app_root = QWidget(); self.app_root.setObjectName("appRoot"); self.app_root.setProperty("dragActive", False); self.setCentralWidget(self.app_root); root = QHBoxLayout(self.app_root); root.setContentsMargins(18, 18, 18, 18); root.setSpacing(16); sidebar = QFrame()
        
        sidebar.setObjectName("glassSidebar")
        
        sidebar.setFixedWidth(274)
        
        side = QVBoxLayout(sidebar); side.setContentsMargins(16, 16, 16, 16); side.setSpacing(10); brand_row = QHBoxLayout(); brand_row.setSpacing(0)
        
        title_box = QVBoxLayout(); title_box.setSpacing(1); title = QLabel("SnapSeek"); title.setObjectName("title"); subtitle = QLabel("本地以图搜图")
        
        subtitle.setObjectName("subtitle"); title_box.addWidget(title); title_box.addWidget(subtitle); brand_row.addLayout(title_box, 1); side.addLayout(brand_row); self.folder_label = QLabel("未选择图库文件夹")
        
        self.folder_label.setObjectName("folderLabel")
        
        self.folder_label.setWordWrap(True); side.addWidget(self.folder_label); self.choose_btn = GlassButton("选择图库")
        
        self.choose_btn.clicked.connect(self.choose_folder); self.scan_btn = GlassButton("扫描更新"); self.scan_btn.clicked.connect(self.start_scan); self.image_btn = GlassButton("图片搜图")
        
        self.image_btn.clicked.connect(self.choose_search_image); self.clean_btn = GlassButton("管理图库")
        
        self.clean_btn.clicked.connect(self.manage_gallery); self.rebuild_btn = GlassButton("重建索引")
        
        self.rebuild_btn.clicked.connect(self.rebuild_index); self.toolbox_btn = GlassButton("工具箱"); self.toolbox_btn.clicked.connect(self.open_toolbox)
        
        self.side_buttons = (self.choose_btn,
            self.scan_btn,
            self.image_btn,
            self.clean_btn,
            self.rebuild_btn,
            self.toolbox_btn); button_grid = QGridLayout(); button_grid.setContentsMargins(0, 2, 0, 2); button_grid.setHorizontalSpacing(10); button_grid.setVerticalSpacing(8)
        
        for index, button in enumerate(self.side_buttons):
            button.setObjectName("sideTileButton")
            button.setFixedSize(button.sizeHint())
            button_grid.addWidget(button, index // 2, index % 2, Qt.AlignCenter)
        side.addLayout(button_grid); self.drop_box = DropImageBox(); side.addWidget(self.drop_box); side.addStretch(1)
        
        self.progress = QProgressBar()
        
        self.progress.setRange(0, 100); self.progress.setValue(0); self.progress.setTextVisible(True); self.status_label = QLabel("就绪"); self.status_label.setObjectName("status")
        
        self.status_label.setWordWrap(True); self.stats_label = QLabel(""); self.stats_label.setObjectName("status")
        
        self.stats_label.setWordWrap(True); self.member_status_label = QLabel(""); self.member_status_label.setObjectName("status"); self.member_status_label.setWordWrap(True)
        
        self.member_btn = GlassButton("会员中心"); self.member_btn.setObjectName("smallButton")
        
        self.member_btn.clicked.connect(self.open_membership); self.member_btn.setMinimumSize(self.member_btn.minimumSizeHint()); side.addWidget(self.progress)
        
        side.addWidget(self.status_label)
        
        side.addWidget(self.stats_label); side.addWidget(self.member_status_label); side.addWidget(self.member_btn); content = QFrame()
        
        content.setObjectName("glassContent"); content_layout = QVBoxLayout(content); content_layout.setContentsMargins(16, 16, 16, 16); content_layout.setSpacing(12); header = QHBoxLayout(); result_title = QLabel("搜索结果")
        
        result_title.setObjectName("resultTitle"); self.result_hint = QLabel(f"最多显示 {RESULT_LIMIT} 个相似结果"); self.result_hint.setObjectName("muted")
        
        self.auto_shutdown_check = QCheckBox("扫描完成自动关机"); self.auto_shutdown_check.setObjectName("autoShutdown"); self.auto_shutdown_check.setChecked(False); self.auto_shutdown_check.setToolTip(f"开启后，本次扫描完成将启动 {SHUTDOWN_DELAY_SECONDS} 秒关机倒计时")
        
        header.addWidget(result_title)
        
        header.addStretch(1)
        
        header.addWidget(self.auto_shutdown_check); header.addWidget(self.result_hint); content_layout.addLayout(header); export_bar = QHBoxLayout(); export_bar.setSpacing(10)
        
        self.selection_label = QLabel("已选 0 张")
        
        self.selection_label.setObjectName("muted"); self.selection_label.setMinimumWidth(68); self.select_all_check = QCheckBox("全选"); self.select_all_check.setObjectName("resultSelectAll")
        
        self.export_dir_label = QLabel(""); self.export_dir_label.setObjectName("muted")
        
        self.export_dir_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter); self.export_dir_label.setMaximumWidth(190); self.change_export_dir_btn = GlassButton("更改目录")
        
        self.change_export_dir_btn.setObjectName("smallButton"); self.change_export_dir_btn.setMinimumSize(self.change_export_dir_btn.minimumSizeHint())
        
        self.change_export_dir_btn.clicked.connect(self.choose_export_directory); self.export_selected_btn = GlassButton("导出选中"); self.export_selected_btn.setObjectName("smallButton")
        
        self.export_selected_btn.setMinimumSize(self.export_selected_btn.minimumSizeHint())
        
        self.export_selected_btn.setEnabled(False); self.export_selected_btn.clicked.connect(self.export_selected_images)
        
        export_bar.addWidget(self.selection_label); export_bar.addWidget(self.select_all_check); export_bar.addStretch(1)
        
        export_bar.addWidget(self.export_dir_label); export_bar.addWidget(self.change_export_dir_btn); export_bar.addWidget(self.export_selected_btn)
        
        content_layout.addLayout(export_bar); self.results_grid = ResultsGrid(); self.results_grid.exportRequested.connect(self.export_image)
        
        self.results_grid.openRequested.connect(self.open_result_location)
        
        self.results_grid.selectionChanged.connect(self.on_result_selection_changed)
        
        self.select_all_check.toggled.connect(self.results_grid.set_all_selected); content_layout.addWidget(self.results_grid, 1); self._update_export_directory_ui()
        
        root.addWidget(sidebar); root.addWidget(content, 1)
    
    def _apply_style(self) -> "None":
        self.setStyleSheet('\n            QWidget#appRoot {\n                background: rgba(233, 241, 245, 188);\n                color: #26343b;\n                font-family: "Microsoft YaHei", "Segoe UI";\n                font-size: 14px;\n            }\n            QWidget#appRoot[dragActive="true"] {\n                background: rgba(255, 235, 216, 214);\n            }\n            QDialog {\n                background: rgb(233, 241, 245);\n                color: #26343b;\n            }\n            QFrame#glassSidebar, QFrame#glassContent, QFrame#resultCard {\n                background: rgba(255, 255, 255, 118);\n                border: 1px solid rgba(255, 255, 255, 198);\n                border-radius: 8px;\n            }\n            QFrame#resultCard:hover {\n                background: rgba(255, 255, 255, 166);\n                border-color: rgba(255, 255, 255, 236);\n            }\n            QFrame#resultCard[selected="true"] {\n                background: rgba(255, 241, 226, 202);\n                border: 2px solid rgba(230, 137, 58, 186);\n            }\n            QLabel#title {\n                color: #26343b;\n                font-size: 26px;\n                font-weight: 800;\n            }\n            QLabel#subtitle, QLabel#muted, QLabel#status, QLabel#path, QLabel#folderLabel {\n                color: #64757e;\n            }\n            QLabel#resultTitle {\n                color: #26343b;\n                font-size: 20px;\n                font-weight: 700;\n            }\n            QLabel#dialogTitle {\n                color: #26343b;\n                font-size: 22px;\n                font-weight: 800;\n            }\n            QLabel#fileName {\n                color: #26343b;\n                font-weight: 700;\n            }\n            QLabel#score {\n                color: #c46a22;\n                font-weight: 700;\n            }\n            QLabel#placeholder {\n                color: #81929a;\n                min-height: 360px;\n            }\n            QLabel#thumb {\n                background: rgba(255, 255, 255, 122);\n                border: 1px solid rgba(255, 255, 255, 208);\n                border-radius: 8px;\n            }\n            QFrame#dropBox {\n                background: rgba(255, 255, 255, 82);\n                border: 1px dashed rgba(221, 141, 73, 164);\n                border-radius: 8px;\n                color: #4b606a;\n            }\n            QCheckBox#resultSelect, QCheckBox#resultSelectAll, QCheckBox#autoShutdown {\n                color: #40525b;\n                spacing: 6px;\n                font-weight: 700;\n            }\n            QCheckBox#resultSelect::indicator, QCheckBox#resultSelectAll::indicator,\n            QCheckBox#autoShutdown::indicator {\n                width: 15px;\n                height: 15px;\n                border: 1px solid rgba(129, 157, 171, 150);\n                border-radius: 4px;\n                background: rgba(255, 255, 255, 180);\n            }\n            QCheckBox#resultSelect::indicator:checked, QCheckBox#resultSelectAll::indicator:checked,\n            QCheckBox#autoShutdown::indicator:checked {\n                background: rgba(255, 183, 112, 230);\n                border-color: rgba(196, 106, 34, 185);\n            }\n            QLabel#dropPreview {\n                background: rgba(255, 255, 255, 112);\n                border: 1px solid rgba(255, 255, 255, 202);\n                border-radius: 8px;\n                padding: 2px;\n            }\n            QLabel#dropFileName {\n                color: #40525b;\n                font-weight: 700;\n            }\n            QPushButton#sideTileButton {\n                min-width: 96px;\n                min-height: 96px;\n                max-width: 96px;\n                max-height: 96px;\n                padding: 0;\n                color: #26343b;\n                background: transparent;\n                border: none;\n                border-radius: 22px;\n                font-weight: 700;\n            }\n            QPushButton#sideTileButton:hover {\n                background: transparent;\n            }\n            QPushButton#sideTileButton:pressed {\n                background: transparent;\n            }\n            QPushButton#sideTileButton:disabled {\n                color: #89999f;\n                background: transparent;\n            }\n            QPushButton#sideButton {\n                min-height: 42px;\n                padding: 0 14px;\n                text-align: left;\n                color: #26343b;\n                background: transparent;\n                border: none;\n                border-radius: 10px;\n            }\n            QPushButton#sideButton:hover {\n                background: transparent;\n            }\n            QPushButton#sideButton:pressed {\n                background: transparent;\n            }\n            QPushButton#sideButton:disabled {\n                color: #89999f;\n                background: transparent;\n            }\n            QPushButton#smallButton {\n                min-height: 30px;\n                padding: 0 10px;\n                color: #26343b;\n                background: transparent;\n                border: none;\n                border-radius: 8px;\n            }\n            QPushButton#smallButton:hover {\n                background: transparent;\n            }\n            QLineEdit {\n                min-height: 34px;\n                padding: 0 10px;\n                color: #26343b;\n                background: rgba(255, 255, 255, 112);\n                border: 1px solid rgba(255, 255, 255, 188);\n                border-radius: 8px;\n            }\n            QTableWidget {\n                background: rgba(255, 255, 255, 102);\n                border: 1px solid rgba(255, 255, 255, 184);\n                border-radius: 8px;\n                gridline-color: rgba(135, 159, 172, 62);\n                selection-background-color: rgba(255, 181, 112, 96);\n                selection-color: #26343b;\n            }\n            QHeaderView::section {\n                background: rgba(240, 247, 250, 178);\n                color: #4b606a;\n                border: none;\n                border-bottom: 1px solid rgba(135, 159, 172, 84);\n                padding: 7px 8px;\n                font-weight: 700;\n            }\n            QProgressBar {\n                min-height: 12px;\n                max-height: 12px;\n                border: 1px solid rgba(144, 169, 181, 106);\n                border-radius: 6px;\n                background: rgba(255, 255, 255, 96);\n                text-align: center;\n            }\n            QProgressBar::chunk {\n                border-radius: 6px;\n                background: qlineargradient(\n                    x1:0, y1:0, x2:1, y2:0,\n                    stop:0 #ffe6c6,\n                    stop:0.45 #ffbd7a,\n                    stop:1 #ffd09a\n                );\n            }\n            QScrollArea#resultsScroll {\n                background: transparent;\n                border: none;\n            }\n            QWidget#resultsContainer {\n                background: transparent;\n            }\n            QScrollBar:vertical {\n                width: 10px;\n                background: transparent;\n                margin: 2px;\n            }\n            QScrollBar::handle:vertical {\n                min-height: 34px;\n                background: rgba(117, 142, 154, 92);\n                border-radius: 5px;\n            }\n            QScrollBar::handle:vertical:hover {\n                background: rgba(117, 142, 154, 142);\n            }\n            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {\n                height: 0;\n            }\n            ')
    
    def keyPressEvent(self, event) -> "None":
        if event.key() == Qt.Key_V and event.modifiers() & Qt.ControlModifier:
            self.search_from_clipboard()
            event.accept()
            return None
        super().enterEvent(event)
    
    def dragEnterEvent(self, event) -> "None":
        if self._can_search_mime(event.mimeData()):
            self._set_window_drag_active(True)
            event.acceptProposedAction()
            return None
        event.ignore()
    
    def dragMoveEvent(self, event) -> "None":
        if self._can_search_mime(event.mimeData()):
            event.acceptProposedAction()
            return None
        event.ignore()
    
    def dragLeaveEvent(self, event) -> "None":
        self._set_window_drag_active(False); event.accept()
    
    def dropEvent(self, event) -> "None":
        mime_data = event.mimeData(); path = _supported_image_from_mime(mime_data)
        if path is not None and mime_data.hasImage():
            path = self._save_dropped_image_data(mime_data.imageData())
        self._set_window_drag_active(False, restore_status=False)
        if path is not None:
            self.status_label.setText("拖入的内容不是支持的图片")
            event.ignore()
            return None
        self.drop_box.set_image_path(path)
        
        self.start_image_search(str(path)); event.acceptProposedAction()
    
    def _can_search_mime(self, mime_data) -> "bool":
        if not _supported_image_from_mime(mime_data) is not None:
            _supported_image_from_mime(mime_data) is not None
        
        return mime_data.hasImage()
    
    def _save_dropped_image_data(self, image_data) -> "Path | None":
        if not image_data is None and hasattr(image_data, "save"):
            return None
        query_dir = (config.DATA_DIR) / "drag_queries"; query_dir.mkdir(parents=True, exist_ok=True); target = query_dir / f"drop_{uuid4().hex}.png"
        try:
            if image_data.save(str(target), "PNG"):
                return target
            while 1:
                target.unlink(missing_ok=True)
        except:
            pass
    
    def _set_window_drag_active(self, active: "bool", *, restore_status: "bool") -> "None":
        if active and self._drag_status_before is not None:
            self._drag_status_before = self.status_label.text()
            self.status_label.setText("松开图片即可开始搜图")
        elif not active:
            if restore_status and self._drag_status_before is None:
                self.status_label.setText(self._drag_status_before)
            self._drag_status_before = None
        self.app_root.setProperty("dragActive", active)
        
        self.app_root.style().unpolish(self.app_root)
        
        self.app_root.style().polish(self.app_root); self.app_root.update()
    
    def _setup_system_tray(self) -> "None":
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        icon = QIcon(str(resource_path("assets/snapseek_icon.ico"))); self.tray_icon = QSystemTrayIcon(icon, self); self.tray_icon.setToolTip("SnapSeek - 本地以图搜图"); menu = QMenu(self); show_action = QAction("显示SnapSeek", self); show_action.triggered.connect(self.show_from_tray); exit_action = QAction("彻底退出", self)
        
        exit_action.triggered.connect(self.request_full_exit); menu.addAction(show_action); menu.addSeparator(); menu.addAction(exit_action); self.tray_icon.setContextMenu(menu)
        
        self.tray_icon.activated.connect(self.on_tray_activated)
        
        self.tray_icon.show()
    
    def on_tray_activated(self, reason) -> "None":
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
    QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_from_tray()
            return None
    
    def show_from_tray(self) -> "None":
        self.showNormal(); self.raise_(); self.activateWindow()
        if not self.services.embedder.is_loaded:
            if not self._foreground_worker_running():
                self.status_label.setText("正在后台恢复 AI 模型")
                QTimer.singleShot(100, self.start_model_warmup)
                return None
            return None
    
    def request_full_exit(self) -> "None":
        running_tasks = self._running_task_names()
        if running_tasks:
            self.show_from_tray()
            QMessageBox.information(self, "任务仍在运行", f"正在进行：{"、".join(running_tasks)}。\n\n请等待任务完成后再彻底退出。")
            return None
        self._force_exit = True
        if self.tray_icon is None:
            self.tray_icon.hide()
        self.close(); QApplication.instance().quit()
    
    def start_model_warmup(self) -> "None":
        self.model_idle_timer.stop()
        if self.services.embedder.is_loaded:
            self._schedule_model_sleep()
            return None
        elif self.warmup_worker is None and self.warmup_worker.isRunning():
            return None
        self.status_label.setText("正在后台加载 AI 模型，界面可以继续使用"); self.warmup_worker = ModelWarmupWorker(self.services)
        
        self.warmup_worker.ready.connect(self.on_model_ready); self.warmup_worker.failed.connect(self.on_model_warmup_failed); self.warmup_worker.start()
    
    def on_model_ready(self, elapsed: "float", device_name: "str") -> "None":
        LOGGER.info("AI model and vector index ready in %.2fs on %s", elapsed, device_name or "unknown")
        if not self._foreground_worker_running():
            device_text = "CPU"
            self.status_label.setText(f"AI 模型已就绪（{device_text}，{elapsed:.1f} 秒）")
        pending_path = self.pending_search_path; self.pending_search_path = None
        if pending_path:
            QTimer.singleShot(0, (lambda path=pending_path: self._start_image_search_now(path)))
            return None
        elif not self.isVisible():
            self._release_idle_model()
            return None
        self._schedule_model_sleep()
    
    def on_model_warmup_failed(self, message: "str") -> "None":
        LOGGER.error("AI model warmup failed: %s", message)
        if self.pending_search_path:
            self.pending_search_path = None
            self._set_busy(False, "AI 模型加载失败")
            QMessageBox.critical(self, "AI 模型加载失败", message)
            return None
        self.status_label.setText("AI 模型加载失败，请重新尝试搜图")
    
    def choose_folder(self) -> "None":
        folder = QFileDialog.getExistingDirectory(self, "选择图库文件夹")
        if folder:
            self.current_folder = folder
            self.folder_label.setText(folder)
            return None
    
    def start_scan(self) -> "None":
        if not self.current_folder:
            self.choose_folder()
        if not self.current_folder:
            return None
        self.model_idle_timer.stop(); self._set_busy(True, "扫描中"); self.results_grid.clear(); self.scan_worker = ScanWorker(self.services, self.current_folder)
        
        self.scan_worker.progress.connect(self.on_scan_progress); self.scan_worker.completed.connect(self.on_scan_completed); self.scan_worker.failed.connect(self.on_worker_failed)
        
        self.scan_worker.start()
    
    def manage_gallery(self) -> "None":
        folders = self.services.db.list_gallery_folders()
        if not folders:
            QMessageBox.information(self, "图库管理", "当前图库没有可清理的记录。")
            return None
        dialog = GalleryManagerDialog(folders, self)
        if dialog.exec() != QDialog.Accepted:
            return None
        selected = dialog.selected_folders()
        if not selected:
            return None
        preview = "\n".join(selected[:6])
        if len(selected) > 6:
            preview += f"\n... 另有 {len(selected) - 6} 个文件夹"
        
        answer = QMessageBox.question(self, "清理图库", f"只会清理图库记录和向量索引，不会删除原文件。\n\n确认清理选中的 {len(selected)} 个文件夹：\n{preview}", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer != QMessageBox.Yes:
            return None
        self._set_busy(True, "清理图库中"); self.results_grid.clear()
        
        self.clean_worker = CleanFoldersWorker(self.services, selected)
        
        self.clean_worker.completed.connect(self.on_clean_completed); self.clean_worker.failed.connect(self.on_worker_failed)
        
        self.clean_worker.start()
    
    def rebuild_index(self) -> "None":
        try:
            info = self.services.vector_index.build(self.services.embedder.model_key)
            self.status_label.setText(f"索引完成：{info["count"]} 张")
            self._refresh_stats()
        except:
            pass
    
    def open_toolbox(self) -> "None":
        if self.toolbox_window is not None:
            self.toolbox_window = BatchProcessorWindow(self)
        self.toolbox_window.show(); self.toolbox_window.raise_(); self.toolbox_window.activateWindow(); self.status_label.setText("工具箱已打开")
    
    def open_membership(self) -> "None":
        if self.membership_dialog is not None:
            self.membership_dialog = MembershipDialog(self.license_manager, self)
            self.membership_dialog.licenseChanged.connect(self._refresh_license_status)
        self.membership_dialog.refresh_status(); self.membership_dialog.show(); self.membership_dialog.raise_()
        
        self.membership_dialog.activateWindow()
    
    def on_scan_progress(self, done: "int", total: "int", path: "str", message: "str") -> "None":
        self.progress.setRange(0, 100); value = 0; self.progress.setValue(value); self.status_label.setText(f"{message} {done}/{total}: {Path(path).name}")
    
    def on_scan_completed(self, result: "dict") -> "None":
        self._set_busy(False, "扫描完成"); self.progress.setValue(100); self.status_label.setText(f"完成：新增/更新 {result["processed"]}，跳过 {result["skipped"]}，失败 {result["errors"]}，索引 {result["indexed"]}"); self._refresh_stats(); self._schedule_model_sleep()
        if self.auto_shutdown_check.isChecked():
            QTimer.singleShot(0, self._schedule_shutdown_after_scan)
            return None
    
    def _schedule_shutdown_after_scan(self) -> "None":
        if not self.auto_shutdown_check.isChecked():
            return None
        self.auto_shutdown_check.setChecked(False)
        if sys.platform != "win32":
            QMessageBox.warning(self, "无法自动关机", "自动关机功能仅支持 Windows。")
            return None
        exit_code = QProcess.execute("shutdown.exe", ["/s", "/t", str(SHUTDOWN_DELAY_SECONDS), "/c", f"SnapSeek扫描完成，电脑将在 {SHUTDOWN_DELAY_SECONDS} 秒后自动关机。"])
        if exit_code != 0:
            LOGGER.error("Could not schedule Windows shutdown, exit code: %s", exit_code)
            QMessageBox.warning(self, "自动关机设置失败", "扫描已经完成，但 Windows 关机倒计时启动失败。电脑不会自动关机。")
            return None
        self.status_label.setText(f"扫描完成，电脑将在 {SHUTDOWN_DELAY_SECONDS} 秒后自动关机"); dialog = QMessageBox(self); dialog.setIcon(QMessageBox.Information); dialog.setWindowTitle("扫描完成，准备关机")
        
        dialog.setText(f"图库扫描已经完成，电脑将在 {SHUTDOWN_DELAY_SECONDS} 秒后自动关机。")
        
        dialog.setInformativeText("需要继续使用电脑时，请点击“取消关机”。"); cancel_button = dialog.addButton("取消关机", QMessageBox.RejectRole); dialog.addButton("继续关机", QMessageBox.AcceptRole); dialog.setDefaultButton(cancel_button)
        
        dialog.exec()
        if dialog.clickedButton() != cancel_button:
            return None
        
        abort_code = QProcess.execute("shutdown.exe", ["/a"])
        if abort_code == 0:
            self.status_label.setText("扫描完成，已取消自动关机")
            return None
        LOGGER.error("Could not abort Windows shutdown, exit code: %s", abort_code); QMessageBox.warning(self, "取消关机失败", "Windows 没有成功取消关机，请立即保存工作并在系统中手动取消关机。")
    
    def on_clean_completed(self, result: "dict") -> "None":
        self._set_busy(False, "清理完成"); self.progress.setValue(100); self.status_label.setText(f"已从 {result["folders"]} 个文件夹清理 {result["removed"]} 张，当前索引 {result["indexed"]} 张"); self._refresh_stats()
    
    def choose_search_image(self) -> "None":
        path, _ = QFileDialog.getOpenFileName(self, "选择搜索图片", "", config.IMAGE_FILE_DIALOG_FILTER)
        if path:
            self.start_image_search(path)
            return None
    
    def search_from_clipboard(self) -> "None":
        clipboard = QApplication.clipboard(); mime = clipboard.mimeData()
        if mime.hasImage():
            image = clipboard.image()
            if image.isNull():
                self.status_label.setText("剪贴板里没有可用图片")
                return None
            query_dir = (config.DATA_DIR) / "clipboard_queries"
            query_dir.mkdir(parents=True, exist_ok=True)
            target = query_dir / f"paste_{uuid4().hex}.png"
            if image.save(str(target), "PNG"):
                self.start_image_search(str(target))
                return None
            self.status_label.setText("保存剪贴板截图失败")
            return None
        elif mime.hasUrls():
            for url in mime.urls():
                if not url.isLocalFile():
                    continue
                path = Path(url.toLocalFile())
                if not is_supported_image(path):
                    pass
                self.start_image_search(str(path))
            return None
        self.status_label.setText("剪贴板里没有图片，截图后按 Ctrl+V 试试")
    
    def start_image_search(self, path: "str") -> "None":
        if self.search_worker is None and self.search_worker.isRunning():
            self.status_label.setText("正在搜索，请等待当前图片完成")
            return None
        elif self._foreground_worker_running():
            self.status_label.setText("当前任务正在运行，请完成后再搜图")
            return None
        self.model_idle_timer.stop(); self.drop_box.set_image_path(path)
        
        if self.warmup_worker is None and self.warmup_worker.isRunning():
            self.pending_search_path = path
            self._set_busy(True, "AI 模型正在加载，完成后会自动搜索这张图片")
            return None
        elif not self.services.embedder.is_loaded:
            self.pending_search_path = path
            self._set_busy(True, "正在加载 AI 模型，完成后会自动搜索这张图片")
            self.start_model_warmup()
            return None
        
        self._start_image_search_now(path)
    
    def _start_image_search_now(self, path: "str") -> "None":
        if self.search_worker is None and self.search_worker.isRunning():
            return None
        self.model_idle_timer.stop()
        try:
            usage = self.license_manager.consume_image_search_quota()
            usage_note = f"（今日免费 {usage.used}"" if usage.limit is not None else "/"{usage.limit}）"
            self._set_busy(True, f"以图搜图：{Path(path).name}{usage_note}")
            self._refresh_license_status()
            self.results_grid.clear()
            self.search_worker = ImageSearchWorker(self.services, path, limit=RESULT_LIMIT)
            self.search_worker.completed.connect(self.on_search_completed)
            self.search_worker.failed.connect(self.on_worker_failed)
            self.search_worker.start()
        except:
            pass
    
    def on_search_completed(self, results: "list[SearchResult]") -> "None":
        self._set_busy(False, f"找到 {len(results)} 个结果"); self.progress.setValue(100); self.results_grid.set_results(results[:RESULT_LIMIT]); self._refresh_license_status(); self._schedule_model_sleep()
    
    def on_result_selection_changed(self, count: "int") -> "None":
        total = self.results_grid.result_count(); self.selection_label.setText(f"已选 {count} 张"); self.export_selected_btn.setEnabled(count > 0); self.select_all_check.blockSignals(True); self.select_all_check.setChecked(total > 0 and count == total)
        
        self.select_all_check.blockSignals(False)
    
    def choose_export_directory(self) -> "Path | None":
        start_dir = self.export_dir if self.export_dir is None else Path.home() / "Desktop"
        if not start_dir.exists():
            start_dir = Path.home()
        folder = QFileDialog.getExistingDirectory(self, "选择导出文件夹", str(start_dir))
        if not folder:
            return None
        export_dir = Path(folder).expanduser().resolve(); self._set_export_directory(export_dir)
        
        self.status_label.setText(f"导出目录：{export_dir}")
        return export_dir
    
    def _set_export_directory(self, export_dir: "Path") -> "None":
        self.export_dir = export_dir; self.settings.setValue("export/last_directory", str(export_dir)); self.settings.sync(); self._update_export_directory_ui()
    
    def _update_export_directory_ui(self) -> "None":
        if self.export_dir is not None:
            self.export_dir_label.setText("导出到：未选择")
            self.export_dir_label.setToolTip("尚未选择导出目录")
            return None
        elif not self.export_dir.name:
            self.export_dir.name
        folder_name = str(self.export_dir); self.export_dir_label.setText(f"导出到：{folder_name}")
        
        self.export_dir_label.setToolTip(str(self.export_dir))
    
    def _ensure_export_directory(self) -> "Path | None":
        if self.export_dir is not None:
            return self.choose_export_directory()
        try:
            self.export_dir.mkdir(parents=True, exist_ok=True)
            return self.export_dir
        except:
            pass
    
    def open_result_location(self, source_path: "str") -> "None":
        if open_in_explorer(Path(source_path)):
            return None
        QMessageBox.warning(self, "打开位置失败", f"无法打开文件所在位置：\n{source_path}")
    
    def export_image(self, source_path: "str") -> "None":
        export_dir = self._ensure_export_directory()
        if export_dir is not None:
            return None
        success, failures = self._export_sources([source_path], export_dir)
        if failures:
            QMessageBox.warning(self, "导出失败", failures[0][1])
            return None
        self.status_label.setText(f"已导出：{success[0]}")
    
    def export_selected_images(self) -> "None":
        selected_paths = self.results_grid.selected_paths()
        if not selected_paths:
            QMessageBox.information(self, "导出选中", "请先勾选要导出的图片。")
            return None
        export_dir = self._ensure_export_directory()
        if export_dir is not None:
            return None
        success, failures = self._export_sources(selected_paths, export_dir); self.results_grid.set_all_selected(False); self.status_label.setText(f"已导出 {len(success)} 张到：{export_dir}")
        if failures:
            failed_names = "\n".join((f"- {Path(path).name}: {error}" for path, error in failures[:8]))
            QMessageBox.warning(self, "部分图片导出失败", f"成功 {len(success)} 张，失败 {len(failures)} 张。\n\n{failed_names}")
            return None
        QMessageBox.information(self, "导出完成", f"已导出 {len(success)} 张图片到：\n{export_dir}")
    
    def _export_sources(self, source_paths: "list[str]", export_dir: "Path") -> "tuple[list[Path], list[tuple[str, str]]]":
        try:
            success = []
            failures = []
            for source_path in source_paths:
                source = Path(source_path)
                if not source.exists() and source.is_file():
                    raise FileNotFoundError("原图片不存在，可能已被移动或删除")
                destination = self._unique_export_destination(source, export_dir)
                shutil.copy2(source, destination)
                success.append(destination)
            return (success, failures)
        except Exception:
            failures.append((source_path, str(exc)))
    
    def _unique_export_destination(self, source: "Path", export_dir: "Path") -> "Path":
        destination = export_dir / (source.name)
        if destination.exists() and source.resolve() != destination.resolve():
            return destination
        index = 1
        while 1:
            candidate = export_dir / f"{source.stem}_{index}{source.suffix}"
            if candidate.exists() and source.resolve() != candidate.resolve():
                return candidate
            index += 1
    
    def on_worker_failed(self, message: "str") -> "None":
        LOGGER.error("Background task failed: %s", message); self._set_busy(False, "发生错误"); self._schedule_model_sleep(); QMessageBox.critical(self, "错误", message)
    
    def _schedule_model_sleep(self) -> "None":
        if self.services.embedder.is_loaded:
            if not self._foreground_worker_running():
                self.model_idle_timer.start()
                return None
            return None
    
    def _release_idle_model(self) -> "None":
        if self._foreground_worker_running():
            self._schedule_model_sleep()
            return None
        elif self.warmup_worker is None and self.warmup_worker.isRunning():
            return None
        elif self.services.embedder.unload():
            if self.isVisible():
                self.status_label.setText("AI 模型已进入内存休眠，搜图时会自动恢复")
                return None
            return None
    
    def _set_busy(self, busy: "bool", message: "str") -> "None":
        for button in self.side_buttons:
            button.setDisabled(busy)
        self.progress.setRange(0, 100)
        if not busy:
            self.progress.setRange(0, 100)
        self.status_label.setText(message)
    
    def _refresh_stats(self) -> "None":
        stats = self.services.db.stats(); self.stats_label.setText(f"图库 {stats["total"]} 张 / 已索引 {stats["indexed"]} / 错误 {stats["errors"]}"); self._refresh_license_status()
    
    def _refresh_license_status(self) -> "None":
        status_text = self.license_manager.status().display_text(); usage = self.license_manager.image_search_usage_status()
        if usage.limit is None:
            status_text = f"{status_text}\n今日搜图 {usage.used}/{usage.limit}"
        self.member_status_label.setText(status_text)
    
    def _foreground_worker_running(self) -> "bool":
        return any((worker.isRunning() for worker in (self.scan_worker,
    self.search_worker,
    self.clean_worker)))
    
    def _running_task_names(self) -> "list[str]":
        workers = (("AI 模型加载", self.warmup_worker), ("图库扫描", self.scan_worker), ("图片搜索", self.search_worker), ("图库清理", self.clean_worker))
        for name, worker in workers:
            pass
        names = [name]; name = name; worker = worker
        
        if self.toolbox_window is None and self.toolbox_window.worker is None and self.toolbox_window.worker.isRunning():
            names.append("批量图片保存")
        return names
        
        worker = None; name = None
    
    def closeEvent(self, event) -> "None":
        if self._force_exit and self.tray_icon is None and self.tray_icon.isVisible():
            event.ignore()
            self.hide()
            if self.toolbox_window is None:
                self.toolbox_window.hide()
            if self.membership_dialog is None:
                self.membership_dialog.hide()
            running_tasks = self._running_task_names()
            if running_tasks:
                detail = "当前任务会在后台继续。"
            else:
                self.model_idle_timer.stop()
                self.services.embedder.unload()
                detail = "已释放 AI 模型内存，恢复窗口时会自动重新加载。"
            self.tray_icon.showMessage("SnapSeek已转到后台", f"{detail} 双击托盘图标或重新打开软件即可恢复。", QSystemTrayIcon.MessageIcon.Information, 3500)
            return None
        running_tasks = self._running_task_names()
        if running_tasks:
            event.ignore()
            QMessageBox.information(self, "任务仍在运行", f"正在进行：{"、".join(running_tasks)}。\n\n请等待任务完成后再退出，避免程序闪退或数据损坏。")
            return None
        super().closeEvent(event)

def notify_existing_instance() -> "bool":
    socket = QLocalSocket(); socket.connectToServer(INSTANCE_SERVER_NAME)
    if not socket.waitForConnected(350):
        socket.abort()
        return False
    socket.write("show"); socket.waitForBytesWritten(350); socket.disconnectFromServer(); return True

def attach_instance_server(app: "QApplication", window: "MainWindow") -> "QLocalServer | None":
    QLocalServer.removeServer(INSTANCE_SERVER_NAME); server = QLocalServer(app)
    if not server.listen(INSTANCE_SERVER_NAME):
        LOGGER.error("Could not start single-instance server: %s", server.errorString())
        return None
    def handle_connection() -> "None":
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            if connection is None:
                connection.waitForReadyRead(200)
                connection.disconnectFromServer()
        window.show_from_tray()
    
    server.newConnection.connect(handle_connection)
    return server

def main() -> "int":
    install_diagnostics(); app = QApplication(sys.argv); app.setApplicationName(config.APP_NAME); app.setApplicationDisplayName(config.APP_NAME); app.setOrganizationName("SnapSeek"); install_qt_message_logging(); app.setWindowIcon(QIcon(str(resource_path("assets/snapseek_icon.ico"))))
    
    app.setQuitOnLastWindowClosed(False)
    
    if notify_existing_instance():
        return 0
    window = MainWindow(); instance_server = attach_instance_server(app, window); window.show(); result = app.exec()
    if instance_server is None:
        instance_server.close()
        QLocalServer.removeServer(INSTANCE_SERVER_NAME)
    return result
