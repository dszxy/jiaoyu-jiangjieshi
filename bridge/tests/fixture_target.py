"""Small Qt target window used by the live alignment smoke test.

It is deliberately a separate process from the bridge so the test proves real
foreground focus, real UIA control lookup and a real click that changes state.
"""
from __future__ import annotations

import os
import sys

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
os.environ["QT_SCALE_FACTOR"] = "1"
os.environ["QT_SCREEN_SCALE_FACTORS"] = "1"

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget  # noqa: E402


class Target(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("讲解师对齐测试靶窗")
        self.resize(720, 360)
        self.setStyleSheet("QWidget { background:#101827; color:#eef6ff; font-size:24px; } QPushButton { background:#56e0c5; color:#071522; border-radius:12px; padding:16px; font-size:24px; font-weight:700; } QLabel#status { color:#ffba60; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(18)
        title = QLabel("讲解师 · 真实点击测试靶窗", self)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.status = QLabel("状态：尚未点击", self)
        self.status.setObjectName("status")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status)
        self.start_button = QPushButton("开始演示", self)
        self.start_button.clicked.connect(self.on_start)
        layout.addWidget(self.start_button)
        self.second_button = QPushButton("确认结果", self)
        self.second_button.clicked.connect(self.on_second)
        layout.addWidget(self.second_button)

    def on_start(self):
        self.status.setText("状态：已点击“开始演示”")

    def on_second(self):
        self.status.setText("状态：已点击“确认结果”")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Target()
    window.show()
    sys.exit(app.exec())
