from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget
from ..license_manager import FREE_BATCH_LIMIT, FREE_DAILY_IMAGE_SEARCH_LIMIT, LicenseError, LicenseManager
from .glass_effect import enable_frosted_window

class MembershipDialog(QDialog):
    licenseChanged = Signal()
    def __init__(self, license_manager: "LicenseManager", parent: "QWidget | None"=None):
        super().resize(parent); self.license_manager = license_manager; enable_frosted_window(self, translucent_client=False); self.setWindowTitle("SnapSeek会员中心"); self.resize(620, 500); self.setMinimumSize(560, 440); self._build_ui(); self._apply_style()
        
        self.refresh_status()
    
    def _build_ui(self) -> "None":
        root = QVBoxLayout(self); root.setContentsMargins(18, 18, 18, 18); root.setSpacing(12); title = QLabel("会员中心"); title.setObjectName("dialogTitle"); subtitle = QLabel(f"免费版以图搜图每天最多 {FREE_DAILY_IMAGE_SEARCH_LIMIT} 次，批量处理每次最多 {FREE_BATCH_LIMIT} 张，会员版不限制。"); subtitle.setObjectName("muted"); root.addWidget(title); root.addWidget(subtitle); status_card = QFrame()
        
        status_card.setObjectName("glassPanel")
        
        status_layout = QVBoxLayout(status_card); status_layout.setContentsMargins(14, 14, 14, 14)
        
        status_layout.setSpacing(8); self.status_label = QLabel(""); self.status_label.setObjectName("statusText"); self.device_label = QLabel("")
        
        self.device_label.setObjectName("muted"); copy_device_btn = QPushButton("复制设备码"); copy_device_btn.clicked.connect(self.copy_device_id); device_row = QHBoxLayout(); device_row.addWidget(self.device_label, 1)
        
        device_row.addWidget(copy_device_btn); status_layout.addWidget(self.status_label); status_layout.addLayout(device_row); root.addWidget(status_card); self.code_edit = QPlainTextEdit()
        
        self.code_edit.setPlaceholderText("把离线授权码粘贴到这里")
        
        root.addWidget(self.code_edit, 1); actions = QHBoxLayout()
        
        activate_btn = QPushButton("激活会员"); activate_btn.setObjectName("primaryButton")
        
        activate_btn.clicked.connect(self.activate_code); import_btn = QPushButton("导入授权文件"); import_btn.clicked.connect(self.import_license_file); clear_btn = QPushButton("清除授权")
        
        clear_btn.clicked.connect(self.clear_license)
        
        close_btn = QPushButton("关闭")
        
        close_btn.clicked.connect(self.accept); actions.addWidget(activate_btn); actions.addWidget(import_btn); actions.addWidget(clear_btn); actions.addStretch(1)
        
        actions.addWidget(close_btn)
        
        root.addLayout(actions)
    
    def _apply_style(self) -> "None":
        self.setStyleSheet('\n            QDialog {\n                background: rgb(233, 241, 245);\n                color: #26343b;\n                font-family: "Microsoft YaHei", "Segoe UI";\n                font-size: 14px;\n            }\n            QLabel#dialogTitle {\n                color: #26343b;\n                font-size: 24px;\n                font-weight: 800;\n            }\n            QLabel#statusText {\n                color: #26343b;\n                font-size: 16px;\n                font-weight: 800;\n            }\n            QLabel#muted {\n                color: #64757e;\n            }\n            QFrame#glassPanel {\n                background: rgba(255, 255, 255, 112);\n                border: 1px solid rgba(255, 255, 255, 194);\n                border-radius: 8px;\n            }\n            QPlainTextEdit {\n                color: #26343b;\n                background: rgba(255, 255, 255, 108);\n                border: 1px solid rgba(255, 255, 255, 186);\n                border-radius: 8px;\n                padding: 9px 10px;\n            }\n            QPushButton {\n                min-height: 34px;\n                padding: 0 14px;\n                color: #26343b;\n                background: rgba(255, 255, 255, 118);\n                border: 1px solid rgba(255, 255, 255, 190);\n                border-radius: 9px;\n                font-weight: 700;\n            }\n            QPushButton:hover {\n                background: rgba(255, 255, 255, 180);\n            }\n            QPushButton:pressed {\n                background: rgba(255, 211, 172, 218);\n            }\n            QPushButton#primaryButton {\n                background: rgba(255, 215, 178, 210);\n            }\n            ')
    
    def refresh_status(self) -> "None":
        status = self.license_manager.status(); self.status_label.setText(status.display_text()); self.device_label.setText(f"本机设备码：{self.license_manager.device_id()}")
    
    def copy_device_id(self) -> "None":
        QApplication.clipboard().setText(self.license_manager.device_id()); QMessageBox.information(self, "会员中心", "设备码已复制。")
    
    def activate_code(self) -> "None":
        code = self.code_edit.toPlainText().strip()
        if not code:
            QMessageBox.warning(self, "会员中心", "请先粘贴授权码。")
            return None
        try:
            status = self.license_manager.activate(code)
            self.code_edit.clear()
            self.refresh_status()
            self.licenseChanged.emit()
            QMessageBox.information(self, "激活成功", status.display_text())
        except:
            pass
    
    def import_license_file(self) -> "None":
        path, _ = QFileDialog.getOpenFileName(self, "导入授权文件", str(Path.home()), "License (*.lic *.json *.txt);;All Files (*.*)")
        if not path:
            return None
        try:
            status = self.license_manager.activate_from_file(Path(path))
            self.refresh_status()
            self.licenseChanged.emit()
            QMessageBox.information(self, "导入成功", status.display_text())
        except:
            pass
    
    def clear_license(self) -> "None":
        answer = QMessageBox.question(self, "清除授权", "确认清除本机会员授权？")
        if answer != QMessageBox.Yes:
            return None
        self.license_manager.clear(); self.refresh_status(); self.licenseChanged.emit()
