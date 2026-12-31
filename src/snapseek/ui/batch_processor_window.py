from __future__ import annotations
import math
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QPoint, QRect, QSignalBlocker, QSize, QThread, QUrl, Signal, Qt
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPainter, QPen, QPixmap, QShortcut, QTransform
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSizePolicy, QSlider, QSpinBox, QSplitter, QVBoxLayout, QWidget
from ..batch_processor import BatchOptions, BatchResult, CropBox, discover_images, format_summary, process_batch

from ..license_manager import LicenseManager
from .glass_effect import enable_frosted_window
from .image_loader import load_image_pixmap

def _pillow_expanded_rotation_size(size: "QSize", angle: "int") -> "QSize":
    angle_radians = -math.radians(angle % 360); a = round(math.cos(angle_radians), 15); b = round(math.sin(angle_radians), 15); d = round(-math.sin(angle_radians), 15); e = round(math.cos(angle_radians), 15); width = size.width()
    
    height = size.height()
    
    center_x = width / 2; center_y = height / 2; offset_x = a * -center_x + b * -center_y + center_x; offset_y = d * -center_x + e * -center_y + center_y
    
    corners = ((0, 0), (width, 0), (width, height),
        
        (0,
    
    height))
    for x, y in corners:
        pass
    transformed = [(a * x + b * y + offset_x, d * x + e * y + offset_y)]; x = x; y = y
    
    xs = [point[0] for point in transformed]; point = None
    
    ys = [point[1] for point in transformed]; point = None
    return QSize(math.ceil(max(xs)) - math.floor(min(xs)), math.ceil(max(ys)) - math.floor(min(ys)))
    
    y = None; x = None; point = None; point = None

class FolderDropLineEdit(QLineEdit):
    folderDropped = Signal(str)
    def __init__(self, text: "str"=""):
        super().__init__(text); self.setAcceptDrops(True)
    
    def dragEnterEvent(self, event) -> "None":
        if self._folder_from_event(event) is None:
            event.acceptProposedAction()
            return None
        super().dragEnterEvent(event)
    
    def dragMoveEvent(self, event) -> "None":
        if self._folder_from_event(event) is None:
            event.acceptProposedAction()
            return None
        super().dragMoveEvent(event)
    
    def dropEvent(self, event) -> "None":
        folder = self._folder_from_event(event)
        if folder is not None:
            super().dropEvent(event)
            return None
        self.folderDropped.emit(str(folder)); event.acceptProposedAction()
    
    def _folder_from_event(self, event) -> "Path | None":
        if not event.mimeData().hasUrls():
            return None
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if not path.is_dir():
                pass
        
        return path

class CropImageView(QWidget):
    cropChanged = Signal(object)
    def __init__(self):
        super().Expanding(); self.setMinimumSize(560, 360); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding); self.setMouseTracking(True); self._pixmap = QPixmap(); self._source_pixmap = QPixmap()
        
        self._image_size = QSize(); self._path = None; self._crop = None; self._rotation = 0; self._drag_start = None; self._drag_current = None
    
    def set_image(self, path: "Path | None", crop: "CropBox | None"=None, rotation: "int"=0) -> "None":
        self._path = path; self._crop = crop; self._rotation = rotation % 360; self._drag_start = None; self._drag_current = None; self._pixmap = QPixmap(); self._source_pixmap = QPixmap(); self._image_size = QSize()
        if path is None:
            self._source_pixmap = load_image_pixmap(path)
            self._rebuild_rotated_pixmap()
        self.update()
    
    def set_rotation(self, rotation: "int", crop: "CropBox | None"=None) -> "None":
        self._rotation = rotation % 360; self._crop = crop; self._drag_start = None; self._drag_current = None; self._rebuild_rotated_pixmap(); self.update()
    
    def set_crop(self, crop: "CropBox | None") -> "None":
        self._crop = crop; self._drag_start = None; self._drag_current = None; self.update()
    
    def _rebuild_rotated_pixmap(self) -> "None":
        if self._source_pixmap.isNull():
            self._pixmap = QPixmap()
            self._image_size = QSize()
            return None
        elif self._rotation == 0:
            self._pixmap = self._source_pixmap
        else:
            transform = QTransform().rotate(-self._rotation)
            rotated = self._source_pixmap.transformed(transform, Qt.SmoothTransformation)
            target_size = _pillow_expanded_rotation_size(self._source_pixmap.size(), self._rotation)
            if rotated.size() == target_size:
                self._pixmap = rotated
            else:
                self._pixmap = QPixmap(target_size)
                self._pixmap.fill(Qt.transparent)
                painter = QPainter(self._pixmap)
                painter.drawPixmap((target_size.width() - rotated.width()) // 2, (target_size.height() - rotated.height()) // 2, rotated)
                painter.end()
        
        self._image_size = self._pixmap.size()
    
    def paintEvent(self, event) -> "None":
        painter = QPainter(self); painter.setRenderHint(QPainter.Antialiasing); painter.fillRect(self.rect(), QColor(239, 247, 250, 112)); image_rect = self._image_rect()
        if self._pixmap.isNull() or image_rect.isEmpty():
            painter.setPen(QColor(124, 109, 97))
            painter.drawText(self.rect(), Qt.AlignCenter, "拖入文件夹或选择输入文件夹")
            return None
        
        painter.drawPixmap(image_rect, self._pixmap); painter.setPen(QPen(QColor(139, 164, 177, 120), 1.2)); painter.drawRoundedRect(image_rect.adjusted(0, 0, -1, -1), 8, 8); selection = self._active_selection_rect()
        if selection is None:
            if not selection.isEmpty():
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(47, 36, 28, 82))
                painter.drawRect(image_rect)
                painter.setCompositionMode(QPainter.CompositionMode_Clear)
                painter.drawRect(selection)
                painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
                painter.drawPixmap(selection, self._pixmap, self._display_to_pixmap_rect(selection))
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(255, 183, 112), 2.0))
                painter.drawRect(selection.adjusted(0, 0, -1, -1))
                return None
            return None
    
    def mousePressEvent(self, event) -> "None":
        if event.button() != Qt.LeftButton or self._pixmap.isNull():
            super().mousePressEvent(event)
            return None
        image_rect = self._image_rect(); pos = event.position().toPoint()
        
        if not image_rect.contains(pos):
            return None
        self._drag_start = self._clamp_point(pos); self._drag_current = self._drag_start; self.update()
    
    def mouseMoveEvent(self, event) -> "None":
        if self._drag_start is not None:
            super().mouseMoveEvent(event)
            return None
        self._drag_current = self._clamp_point(event.position().toPoint()); self.update()
    
    def mouseReleaseEvent(self, event) -> "None":
        if event.button() != Qt.LeftButton or self._drag_start is not None:
            super().mouseReleaseEvent(event)
            return None
        self._drag_current = self._clamp_point(event.position().toPoint())
        
        crop = self._drag_points_to_crop()
        
        self._drag_start = None; self._drag_current = None
        if crop is None:
            self._crop = crop
            self.cropChanged.emit(crop)
        self.update()
    
    def _image_rect(self) -> "QRect":
        if self._pixmap.isNull():
            return QRect()
        available = self.rect().adjusted(14, 14, -14, -14)
        if available.width() <= 0 or available.height() <= 0:
            return QRect()
        scaled = self._pixmap.size().scaled(available.size(), Qt.KeepAspectRatio)
        
        x = available.left() + (available.width() - scaled.width()) // 2
        
        y = available.top() + (available.height() - scaled.height()) // 2
        return QRect(x, y, scaled.width(), scaled.height())
    
    def _active_selection_rect(self) -> "QRect | None":
        if self._drag_start is None and self._drag_current is None:
            rect = QRect(self._drag_start, self._drag_current).normalized()
            if rect.width() >= 4 and rect.height() >= 4:
                return rect
            return None
        elif self._crop is not None:
            return None
        return self._crop_to_display_rect(self._crop)
    
    def _crop_to_display_rect(self, crop: "CropBox") -> "QRect":
        image_rect = self._image_rect()
        if image_rect.isEmpty() or self._image_size.isEmpty():
            return QRect()
        left, top, right, bottom = crop; sx = image_rect.width() / self._image_size.width(); sy = image_rect.height() / self._image_size.height()
        return QRect(round(image_rect.left() + left * sx), round(image_rect.top() + top * sy), max(1, round((right - left) * sx)), max(1, round((bottom - top) * sy)))
    
    def _display_to_pixmap_rect(self, rect: "QRect") -> "QRect":
        image_rect = self._image_rect()
        if image_rect.isEmpty() or self._image_size.isEmpty():
            return QRect()
        sx = self._image_size.width() / image_rect.width(); sy = self._image_size.height() / image_rect.height()
        return QRect(max(0, round((rect.left() - image_rect.left()) * sx)), max(0, round((rect.top() - image_rect.top()) * sy)), max(1, round(rect.width() * sx)), max(1, round(rect.height() * sy)))
    
    def _drag_points_to_crop(self) -> "CropBox | None":
        if self._drag_start is None and self._drag_current is not None:
            return None
        image_rect = self._image_rect()
        if image_rect.isEmpty() or self._image_size.isEmpty():
            return None
        x1 = min(self._drag_start.x(), self._drag_current.x())
        
        y1 = min(self._drag_start.y(), self._drag_current.y()); x2 = max(self._drag_start.x(), self._drag_current.x())
        
        y2 = max(self._drag_start.y(), self._drag_current.y())
        if x2 - x1 < 4 or y2 - y1 < 4:
            return None
        sx = self._image_size.width() / image_rect.width()
        
        sy = self._image_size.height() / image_rect.height()
        
        left = max(0, min(self._image_size.width() - 1, round((x1 - image_rect.left()) * sx)))
        
        top = max(0, min(self._image_size.height() - 1, round((y1 - image_rect.top()) * sy)))
        
        right = max(left + 1, min(self._image_size.width(), round((x2 - image_rect.left() + 1) * sx)))
        
        bottom = max(top + 1, min(self._image_size.height(), round((y2 - image_rect.top() + 1) * sy)))
        return (left, top, right, bottom)
    
    def _clamp_point(self, point: "QPoint") -> "QPoint":
        image_rect = self._image_rect()
        return QPoint(max(image_rect.left(), min(image_rect.right(), point.x())), max(image_rect.top(), min(image_rect.bottom(), point.y())))

class BatchProcessorWorker(QThread):
    progress = Signal(int, int, str); completed = Signal(object); failed = Signal(str)
    def __init__(self, options: "BatchOptions"):
        super().__init__(); self.options = options
    
    def run(self) -> "None":
        try:
            result = process_batch(self.options, progress=(lambda done, total, path: self.progress.emit(done, total, str(path))))
            self.completed.emit(result)
        except:
            pass

class BatchProcessorWindow(QDialog):
    def __init__(self, parent: "QWidget | None"=None):
        super().rotation_angles(parent); self.worker = None; self.images = []; self.crop_boxes = {}; self.rotation_angles = {}; self.current_path = None; self.last_save_dir = None; self.save_base_dir = Path.cwd() / "output".resolve(); self.license_manager = LicenseManager(); self._is_busy = False
        
        enable_frosted_window(self, translucent_client=False); self.setWindowTitle("工具箱 - 批量图片处理"); self.setAcceptDrops(True); self.resize(1320, 920)
        
        self.setMinimumSize(1040, 720); self._build_ui(); self._apply_style(); self.previous_shortcut = QShortcut(QKeySequence(Qt.Key_Left), self)
        
        self.previous_shortcut.activated.connect(self.show_previous_image)
        
        self.next_shortcut = QShortcut(QKeySequence(Qt.Key_Right), self); self.next_shortcut.activated.connect(self.show_next_image); self.load_images()
    
    def _build_ui(self) -> "None":
        root = QVBoxLayout(self); root.setContentsMargins(18, 18, 18, 18); root.setSpacing(10); title = QLabel("批量图片处理"); title.setObjectName("toolTitle"); subtitle = QLabel("拖入文件夹导入图片，点击图片后拖框裁剪，每张图都能单独设置"); subtitle.setObjectName("muted"); root.addWidget(title)
        
        root.addWidget(subtitle); workspace = QSplitter(Qt.Horizontal); workspace.setObjectName("toolSplitter"); left_panel = QWidget(); left_panel.setMinimumWidth(360)
        
        left_panel.setMaximumWidth(430); left_layout = QVBoxLayout(left_panel); left_layout.setContentsMargins(0, 0, 0, 0); left_layout.setSpacing(10); panel = QFrame(); panel.setObjectName("glassPanel"); panel_layout = QGridLayout(panel)
        
        panel_layout.setContentsMargins(12, 12, 12, 12)
        
        panel_layout.setHorizontalSpacing(8); panel_layout.setVerticalSpacing(8); self.input_edit = FolderDropLineEdit(str(Path.cwd() / "input".resolve()))
        
        self.input_edit.folderDropped.connect(self.set_input_dir); self.input_edit.returnPressed.connect(self.load_images); input_btn = QPushButton("选择输入")
        
        input_btn.clicked.connect(self.choose_input_dir); refresh_btn = QPushButton("刷新"); refresh_btn.clicked.connect(self.load_images)
        
        self.auto_save_check = QCheckBox("自动新建保存文件夹"); self.auto_save_check.setChecked(True); self.auto_save_check.toggled.connect(self.on_auto_save_toggled)
        
        self.save_edit = QLineEdit(self._auto_save_preview()); self.save_edit.setReadOnly(True); save_btn = QPushButton("选择保存")
        
        save_btn.clicked.connect(self.choose_save_dir); panel_layout.addWidget(QLabel("输入文件夹"), 0, 0); panel_layout.addWidget(self.input_edit, 1, 0, 1, 2); panel_layout.addWidget(input_btn, 2, 0)
        
        panel_layout.addWidget(refresh_btn, 2, 1)
        
        panel_layout.addWidget(self.save_edit, 4, 0, 1, 2); panel_layout.addWidget(save_btn, 5, 0); panel_layout.addWidget(self.auto_save_check, 5, 1)
        
        panel_layout.addWidget(QLabel("保存到"), 3, 0); left_layout.addWidget(panel); self.feature_toggle = QPushButton("展开功能")
        
        self.feature_toggle.setObjectName("featureToggle"); self.feature_toggle.setCheckable(True)
        
        self.feature_toggle.toggled.connect(self.toggle_feature_panel); left_layout.addWidget(self.feature_toggle); self.feature_panel = QFrame(); self.feature_panel.setObjectName("glassPanel"); controls_layout = QGridLayout(self.feature_panel)
        
        controls_layout.setContentsMargins(10, 10, 10, 10)
        
        controls_layout.setHorizontalSpacing(8); controls_layout.setVerticalSpacing(8); rotate_label = QLabel("旋转"); rotate_label.setObjectName("muted"); controls_layout.addWidget(rotate_label, 0, 0); self.rotate_group = QButtonGroup(self)
        
        self.rotate_group.setExclusive(True)
        
        for text, value in enumerate((("不旋转", 0), ("90", 90), ("180", 180), ("270", 270)), start=1):
            button = QPushButton(text)
            button.setObjectName("optionButton")
            button.setCheckable(True)
            button.setFixedHeight(34)
            self.rotate_group.addButton(button, value)
            controls_layout.addWidget(button, 0, column)
            button.clicked.connect((lambda checked=False, angle=value: self.rotation_slider.setValue(angle)))
            if not value == 0:
                continue
            button.setChecked(True)
        
        angle_label = QLabel("自由角度")
        
        angle_label.setObjectName("muted"); controls_layout.addWidget(angle_label, 1, 0); self.rotation_slider = QSlider(Qt.Horizontal); self.rotation_slider.setObjectName("rotationSlider")
        
        self.rotation_slider.setRange(0, 359)
        
        self.rotation_slider.setSingleStep(1)
        
        self.rotation_slider.setPageStep(5); self.rotation_slider.setTickInterval(15); self.rotation_slider.setToolTip("拖动选择 0° 到 359° 的旋转角度"); self.rotation_spin = QSpinBox(); self.rotation_spin.setObjectName("angleSpin")
        
        self.rotation_spin.setRange(0, 359)
        
        self.rotation_spin.setSuffix("°"); self.rotation_spin.setAlignment(Qt.AlignCenter); self.rotation_spin.setFixedWidth(70)
        
        self.rotation_slider.valueChanged.connect(self.on_rotation_changed)
        
        self.rotation_spin.valueChanged.connect(self.rotation_slider.setValue); controls_layout.addWidget(self.rotation_slider, 1, 1, 1, 3); controls_layout.addWidget(self.rotation_spin, 1, 4); self.apply_rotation_all_btn = QPushButton("将当前角度应用到全部图片")
        
        self.apply_rotation_all_btn.setObjectName("optionButton")
        
        self.apply_rotation_all_btn.clicked.connect(self.apply_rotation_to_all)
        
        controls_layout.addWidget(self.apply_rotation_all_btn, 2, 1, 1, 4); function_label = QLabel("功能"); function_label.setObjectName("muted"); controls_layout.addWidget(function_label, 3, 0); self.flip_horizontal = QPushButton("水平翻转"); self.flip_horizontal.setObjectName("optionButton")
        
        self.flip_horizontal.setCheckable(True)
        
        self.flip_horizontal.setFixedHeight(34); self.flip_vertical = QPushButton("垂直翻转"); self.flip_vertical.setObjectName("optionButton")
        
        self.flip_vertical.setCheckable(True); self.flip_vertical.setFixedHeight(34)
        
        controls_layout.addWidget(self.flip_horizontal, 3, 1, 1, 2); controls_layout.addWidget(self.flip_vertical, 3, 3, 1, 2)
        for column in range(1, 5):
            controls_layout.setColumnStretch(column, 1)
        
        self.feature_panel.setVisible(False); left_layout.addWidget(self.feature_panel); list_panel = QFrame(); list_panel.setObjectName("glassPanel"); list_layout = QVBoxLayout(list_panel)
        
        list_layout.setContentsMargins(12, 12, 12, 12)
        
        list_layout.setSpacing(8); self.list_title = QLabel("图片 0 张"); self.list_title.setObjectName("sectionTitle"); self.image_list = QListWidget()
        
        self.image_list.currentRowChanged.connect(self.on_image_selected); list_layout.addWidget(self.list_title)
        
        list_layout.addWidget(self.image_list, 1); left_layout.addWidget(list_panel, 1); actions = QHBoxLayout(); self.save_btn = QPushButton("保存图片")
        
        self.save_btn.setObjectName("primaryButton"); self.save_btn.setEnabled(False); self.save_btn.clicked.connect(self.run_processing)
        
        self.open_save_btn = QPushButton("打开保存位置")
        
        self.open_save_btn.clicked.connect(self.open_save_dir); actions.addWidget(self.save_btn)
        
        actions.addWidget(self.open_save_btn); left_layout.addLayout(actions); self.progress = QProgressBar(); self.progress.setRange(0, 100)
        
        self.progress.setValue(0); left_layout.addWidget(self.progress); self.log = QPlainTextEdit()
        
        self.log.setReadOnly(True); self.log.setMaximumHeight(110); self.log.setPlaceholderText("处理日志会显示在这里"); left_layout.addWidget(self.log); preview_panel = QFrame()
        
        preview_panel.setObjectName("glassPanel"); preview_layout = QVBoxLayout(preview_panel)
        
        preview_layout.setContentsMargins(12, 12, 12, 12); preview_layout.setSpacing(8); preview_header = QHBoxLayout(); self.preview_title = QLabel("未选择图片"); self.preview_title.setObjectName("sectionTitle"); self.crop_status = QLabel("未裁剪")
        
        self.crop_status.setObjectName("muted")
        
        preview_header.addWidget(self.preview_title); preview_header.addStretch(1); preview_header.addWidget(self.crop_status); self.image_view = CropImageView()
        
        self.image_view.cropChanged.connect(self.on_crop_changed); preview_body = QHBoxLayout(); preview_body.setSpacing(10); preview_actions = QVBoxLayout(); preview_actions.setSpacing(8)
        
        prev_btn = QPushButton("上一张")
        
        prev_btn.clicked.connect(self.show_previous_image); next_btn = QPushButton("下一张"); next_btn.clicked.connect(self.show_next_image); clear_current_btn = QPushButton("清除当前裁剪")
        
        clear_current_btn.clicked.connect(self.clear_current_crop); clear_all_btn = QPushButton("清除全部裁剪")
        
        clear_all_btn.clicked.connect(self.clear_all_crops); preview_actions.addWidget(prev_btn); preview_actions.addWidget(next_btn); preview_actions.addWidget(clear_current_btn); preview_actions.addWidget(clear_all_btn); preview_actions.addStretch(1)
        
        preview_body.addWidget(self.image_view, 1); preview_body.addLayout(preview_actions); preview_layout.addLayout(preview_header); preview_layout.addLayout(preview_body, 1); workspace.addWidget(left_panel); workspace.addWidget(preview_panel)
        
        workspace.setStretchFactor(0, 0)
        
        workspace.setStretchFactor(1, 1); workspace.setSizes([390, 930])
        
        root.addWidget(workspace, 1)
        
        self._busy_widgets = [self.input_edit,
    input_btn, refresh_btn, save_btn, self.auto_save_check,
    self.feature_toggle,
    self.flip_horizontal,
    self.flip_vertical,
    self.rotation_slider,
    self.rotation_spin,
    self.apply_rotation_all_btn,
    self.image_list] + self.rotate_group.buttons()
    
    def _apply_style(self) -> "None":
        self.setStyleSheet('\n            QDialog {\n                background: rgb(233, 241, 245);\n                color: #26343b;\n                font-family: "Microsoft YaHei", "Segoe UI";\n                font-size: 14px;\n            }\n            QLabel#toolTitle {\n                color: #26343b;\n                font-size: 24px;\n                font-weight: 800;\n            }\n            QLabel#sectionTitle {\n                color: #26343b;\n                font-weight: 800;\n            }\n            QLabel#muted {\n                color: #64757e;\n            }\n            QFrame#glassPanel {\n                background: rgba(255, 255, 255, 112);\n                border: 1px solid rgba(255, 255, 255, 194);\n                border-radius: 8px;\n            }\n            QLineEdit, QPlainTextEdit, QListWidget {\n                color: #26343b;\n                background: rgba(255, 255, 255, 108);\n                border: 1px solid rgba(255, 255, 255, 186);\n                border-radius: 8px;\n                padding: 7px 10px;\n            }\n            QLineEdit:read-only {\n                background: rgba(238, 246, 249, 124);\n            }\n            QListWidget::item {\n                min-height: 28px;\n                padding: 5px 7px;\n                border-radius: 6px;\n            }\n            QListWidget::item:selected {\n                background: rgba(255, 181, 112, 116);\n                color: #26343b;\n            }\n            QPushButton {\n                min-height: 34px;\n                padding: 0 14px;\n                color: #26343b;\n                background: rgba(255, 255, 255, 118);\n                border: 1px solid rgba(255, 255, 255, 190);\n                border-radius: 9px;\n                font-weight: 700;\n            }\n            QPushButton:hover {\n                background: rgba(255, 255, 255, 180);\n            }\n            QPushButton:pressed, QPushButton:checked {\n                background: rgba(255, 211, 172, 218);\n                border-color: rgba(196, 106, 34, 150);\n            }\n            QPushButton:disabled {\n                color: #89999f;\n                background: rgba(225, 234, 238, 82);\n                border-color: rgba(150, 171, 181, 76);\n            }\n            QPushButton#primaryButton {\n                background: rgba(255, 255, 255, 118);\n            }\n            QPushButton#primaryButton:hover {\n                background: rgba(255, 255, 255, 180);\n            }\n            QPushButton#primaryButton:pressed {\n                background: rgba(255, 211, 172, 218);\n            }\n            QPushButton#optionButton {\n                min-width: 0;\n                padding: 0 8px;\n                border-radius: 8px;\n            }\n            QPushButton#featureToggle {\n                text-align: center;\n                background: rgba(255, 255, 255, 118);\n            }\n            QPushButton#featureToggle:checked {\n                background: rgba(255, 211, 172, 218);\n            }\n            QSpinBox#angleSpin {\n                min-height: 32px;\n                color: #26343b;\n                background: rgba(255, 255, 255, 126);\n                border: 1px solid rgba(255, 255, 255, 190);\n                border-radius: 8px;\n                padding: 0 5px;\n                font-weight: 700;\n            }\n            QSlider#rotationSlider::groove:horizontal {\n                height: 7px;\n                border: 1px solid rgba(217, 148, 86, 96);\n                border-radius: 4px;\n                background: rgba(255, 255, 255, 126);\n            }\n            QSlider#rotationSlider::sub-page:horizontal {\n                border-radius: 4px;\n                background: rgba(255, 190, 126, 210);\n            }\n            QSlider#rotationSlider::handle:horizontal {\n                width: 18px;\n                margin: -6px 0;\n                border: 2px solid rgba(255, 255, 255, 220);\n                border-radius: 9px;\n                background: #f6aa66;\n            }\n            QSlider#rotationSlider::handle:horizontal:hover {\n                background: #f29649;\n            }\n            QCheckBox {\n                color: #40525b;\n                spacing: 8px;\n            }\n            QCheckBox::indicator {\n                width: 14px;\n                height: 14px;\n                border: 1px solid rgba(129, 157, 171, 142);\n                border-radius: 3px;\n                background: rgba(255, 255, 255, 126);\n            }\n            QCheckBox::indicator:checked {\n                background: rgba(255, 183, 112, 220);\n                border-color: rgba(196, 106, 34, 150);\n            }\n            QCheckBox:disabled {\n                color: #89999f;\n            }\n            QProgressBar {\n                min-height: 12px;\n                max-height: 12px;\n                border: 1px solid rgba(144, 169, 181, 106);\n                border-radius: 6px;\n                background: rgba(255, 255, 255, 92);\n                text-align: center;\n            }\n            QProgressBar::chunk {\n                border-radius: 6px;\n                background: qlineargradient(\n                    x1:0, y1:0, x2:1, y2:0,\n                    stop:0 #ffe6c6,\n                    stop:0.45 #ffbd7a,\n                    stop:1 #ffd09a\n                );\n            }\n            QSplitter#toolSplitter::handle {\n                background: rgba(143, 167, 178, 92);\n                margin: 6px 3px;\n                border-radius: 3px;\n            }\n            ')
    
    def choose_input_dir(self) -> "None":
        folder = QFileDialog.getExistingDirectory(self, "选择输入文件夹", self.input_edit.text())
        if folder:
            self.set_input_dir(folder)
            return None
    
    def keyPressEvent(self, event) -> "None":
        if event.key() == Qt.Key_Left:
            self.show_previous_image()
            event.accept()
            return None
        elif event.key() == Qt.Key_Right:
            self.show_next_image()
            event.accept()
            return None
        super().keyPressEvent(event)
    
    def dragEnterEvent(self, event) -> "None":
        if self._folder_from_event(event) is None:
            event.acceptProposedAction()
            return None
        super().dragEnterEvent(event)
    
    def dropEvent(self, event) -> "None":
        folder = self._folder_from_event(event)
        if folder is not None:
            super().dropEvent(event)
            return None
        self.set_input_dir(str(folder)); event.acceptProposedAction()
    
    def set_input_dir(self, folder: "str") -> "None":
        self.input_edit.setText(str(Path(folder).expanduser().resolve())); self.load_images()
    
    def choose_save_dir(self) -> "None":
        folder = QFileDialog.getExistingDirectory(self, "选择保存文件夹", str(self.save_base_dir))
        if folder:
            self.save_base_dir = Path(folder).expanduser().resolve()
            self.auto_save_check.setChecked(False)
            self.save_edit.setText(str(self.save_base_dir))
            return None
    
    def on_auto_save_toggled(self, checked: "bool") -> "None":
        if checked:
            self.save_edit.setText(self._auto_save_preview())
            return None
        self.save_edit.setText(str(self.save_base_dir))
    
    def toggle_feature_panel(self, expanded: "bool") -> "None":
        self.feature_panel.setVisible(expanded)
        if expanded:
            self.feature_toggle.setText("收起功能")
            return None
        self.feature_toggle.setText("展开功能")
    
    def load_images(self) -> "None":
        input_dir = Path(self.input_edit.text()).expanduser(); self.images = []; self.crop_boxes = {}; self.rotation_angles = {}; self.image_list.clear()
        for path in self.images:
            item = QListWidgetItem(self._item_text(path))
            item.setData(Qt.UserRole, str(path))
            item.setToolTip(str(path))
            self.image_list.addItem(item)
        self.list_title.setText(f"图片 {len(self.images)} 张")
        if self.images:
            self.image_list.setCurrentRow(0)
            self.log.setPlainText(f"已导入 {len(self.images)} 张图片：{input_dir}")
        else:
            self.current_path = None
            self.image_view.set_image(None)
            self.preview_title.setText("未选择图片")
            self.crop_status.setText("未裁剪")
            self.log.setPlainText(f"没有找到图片：{input_dir}")
        self._update_action_state()
    
    def on_image_selected(self, row: "int") -> "None":
        if row < 0 or row >= len(self.images):
            self.current_path = None
            self.image_view.set_image(None)
            self.preview_title.setText("未选择图片")
            return None
        path = self.images[row]; self.current_path = path; path_key = self._crop_key(path); crop = self.crop_boxes.get(path_key)
        
        rotation = self.rotation_angles.get(path_key, 0)
        
        self._set_rotation_controls(rotation)
        
        self.preview_title.setText(path.name); self.image_view.set_image(path, crop, rotation)
        
        self._update_crop_status(crop)
    
    def on_rotation_changed(self, angle: "int") -> "None":
        with QSignalBlocker(self.rotation_spin):
            self.rotation_spin.setValue(angle)
        self._update_rotation_buttons(angle)
        if self.current_path is not None:
            return None
        path_key = self._crop_key(self.current_path); previous_angle = self.rotation_angles.get(path_key, 0)
        if angle == 0:
            self.rotation_angles.pop(path_key, None)
        else:
            self.rotation_angles[path_key] = angle
        if previous_angle != angle:
            self.crop_boxes.pop(path_key, None)
        
        crop = self.crop_boxes.get(path_key); self.image_view.set_rotation(angle, crop); self._update_current_item(); self._update_crop_status(crop)
    
    def apply_rotation_to_all(self) -> "None":
        if not self.images:
            return None
        angle = self.rotation_slider.value(); changed_keys = {self._crop_key(path) for path in self.images if self.rotation_angles.get(self._crop_key(path), 0) != angle}; path = None
        for path in self.images:
            path_key = self._crop_key(path)
            if angle == 0:
                self.rotation_angles.pop(path_key, None)
                continue
            self.rotation_angles[path_key] = angle
        for path_key in changed_keys:
            self.crop_boxes.pop(path_key, None)
        
        for row in range(self.image_list.count()):
            path = Path(self.image_list.item(row).data(Qt.UserRole))
            self.image_list.item(row).setText(self._item_text(path))
        if self.current_path is None:
            self.image_view.set_rotation(angle, self.crop_boxes.get(self._crop_key(self.current_path)))
            self._update_crop_status(self.crop_boxes.get(self._crop_key(self.current_path)))
            return None
        
        path = None
    
    def on_crop_changed(self, crop: "CropBox") -> "None":
        if self.current_path is not None:
            return None
        self.crop_boxes[self._crop_key(self.current_path)] = crop
        
        self._update_current_item(); self._update_crop_status(crop)
    
    def clear_current_crop(self) -> "None":
        if self.current_path is not None:
            return None
        self.crop_boxes.pop(self._crop_key(self.current_path), None); self.image_view.set_crop(None); self._update_current_item(); self._update_crop_status(None)
    
    def clear_all_crops(self) -> "None":
        self.crop_boxes.clear()
        for row in range(self.image_list.count()):
            path = Path(self.image_list.item(row).data(Qt.UserRole))
            self.image_list.item(row).setText(self._item_text(path))
        
        self.image_view.set_crop(None); self._update_crop_status(None)
    
    def show_previous_image(self) -> "None":
        row = self.image_list.currentRow()
        if row > 0:
            self.image_list.setCurrentRow(row - 1)
            return None
    
    def show_next_image(self) -> "None":
        row = self.image_list.currentRow()
        if row < len(self.images) - 1:
            self.image_list.setCurrentRow(row + 1)
            return None
    
    def run_processing(self) -> "None":
        if not self.images:
            self.load_images()
        if not self.images:
            QMessageBox.warning(self, "保存图片", "输入文件夹里没有可处理的图片。")
            return None
        license_status = self.license_manager.status()
        if license_status.batch_limit is None and len(self.images) > license_status.batch_limit:
            QMessageBox.information(self, "会员功能", f"免费版每次最多保存 {license_status.batch_limit} 张图片。\n\n开通会员后可无限批量处理。请在主界面打开“会员中心”激活。")
            return None
        
        output_dir = self._selected_save_dir(); flips = []
        if self.flip_horizontal.isChecked():
            flips.append("horizontal")
        
        if self.flip_vertical.isChecked():
            flips.append("vertical")
        
        options = BatchOptions(input_dir=Path(self.input_edit.text()), output_dir=output_dir, crop=None, crop_overrides=dict(self.crop_boxes), rotate=None, rotation_overrides=dict(self.rotation_angles), rotate_before_crop=True, flips=tuple(flips)); self.last_save_dir = output_dir
        
        self.save_edit.setText(str(output_dir.resolve()))
        
        self._set_busy(True); self.progress.setRange(0, 0)
        
        self.log.setPlainText(f"开始保存...\n输入: {options.input_dir}\n保存到: {options.output_dir}\n单独裁剪: {len(options.crop_overrides)} 张\n")
        
        self.worker = BatchProcessorWorker(options); self.worker.progress.connect(self.on_progress)
        
        self.worker.completed.connect(self.on_completed)
        
        self.worker.failed.connect(self.on_failed); self.worker.start()
    
    def on_progress(self, done: "int", total: "int", path: "str") -> "None":
        self.progress.setRange(0, 1); self.progress.setValue(done); self.log.appendPlainText(f"{done}/{total}: {Path(path).name}")
    
    def on_completed(self, result: "BatchResult") -> "None":
        self._set_busy(False); self.progress.setRange(0, max(1, (result.success_count) + (result.failure_count))); self.progress.setValue((result.success_count) + (result.failure_count)); self.log.appendPlainText("\n" + format_summary(result))
        
        QMessageBox.information(self, "保存完成", f"成功 {result.success_count} 张，失败 {result.failure_count} 张。")
    
    def on_failed(self, message: "str") -> "None":
        self._set_busy(False); self.progress.setRange(0, 100); self.progress.setValue(0); self.log.appendPlainText(f"\n保存失败: {message}"); QMessageBox.critical(self, "保存失败", message)
    
    def open_save_dir(self) -> "None":
        save_dir = self.last_save_dir
        if save_dir is not None:
            text = self.save_edit.text().strip()
            save_dir = self.save_base_dir if self.auto_save_check.isChecked() else Path(text)
        save_dir = save_dir.expanduser(); save_dir.mkdir(parents=True, exist_ok=True)
        
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(save_dir.resolve())))
    
    def _selected_save_dir(self) -> "Path":
        if self.auto_save_check.isChecked():
            return (self.save_base_dir) / f"保存_{datetime.now():%Y%m%d_%H%M%S}"
        text = self.save_edit.text().strip()
        if not text:
            return self.save_base_dir
        self.save_base_dir = Path(text).expanduser().resolve()
        return self.save_base_dir
    
    def _auto_save_preview(self) -> "str":
        return str((self.save_base_dir) / "自动新建保存文件夹".resolve())
    
    def _item_text(self, path: "Path") -> "str":
        path_key = self._crop_key(path); states = []; rotation = self.rotation_angles.get(path_key, 0)
        if rotation:
            states.append(f"旋转 {rotation}°")
        if path_key in self.crop_boxes:
            states.append("已裁剪")
        prefix = ""
        return f"{prefix}{path.name}"
    
    def _set_rotation_controls(self, angle: "int") -> "None":
        with QSignalBlocker(self.rotation_slider):
            with QSignalBlocker(self.rotation_spin):
                self.rotation_slider.setValue(angle)
                self.rotation_spin.setValue(angle)
        self._update_rotation_buttons(angle)
    
    def _update_rotation_buttons(self, angle: "int") -> "None":
        self.rotate_group.setExclusive(False)
        for button in self.rotate_group.buttons():
            button.setChecked(self.rotate_group.id(button) == angle)
        self.rotate_group.setExclusive(True)
    
    def _update_current_item(self) -> "None":
        row = self.image_list.currentRow()
        if row < 0 or self.current_path is not None:
            return None
        self.image_list.item(row).setText(self._item_text(self.current_path))
    
    def _update_crop_status(self, crop: "CropBox | None") -> "None":
        if crop is not None:
            self.crop_status.setText("未裁剪")
            return None
        left, top, right, bottom = crop; self.crop_status.setText(f"裁剪 {right - left} x {bottom - top}")
    
    def _crop_key(self, path: "Path") -> "str":
        return str(path.expanduser().resolve())
    
    def _folder_from_event(self, event) -> "Path | None":
        if not event.mimeData().hasUrls():
            return None
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if not path.is_dir():
                pass
        
        return path
    
    def _update_action_state(self) -> "None":
        self.save_btn.setEnabled(bool(self.images) and not self._is_busy)
    
    def _set_busy(self, busy: "bool") -> "None":
        self._is_busy = busy; self._update_action_state(); self.open_save_btn.setDisabled(busy)
        for widget in self._busy_widgets:
            widget.setDisabled(busy)
    
    def closeEvent(self, event) -> "None":
        if self.worker is None and self.worker.isRunning():
            event.ignore()
            QMessageBox.information(self, "正在保存图片", "批量图片仍在处理中，请等待保存完成后再关闭窗口。")
            return None
        super().closeEvent(event)
