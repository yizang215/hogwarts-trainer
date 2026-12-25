"""霍格沃茨典雅暗金 / 墨绿深色主题 QSS。"""

HOGWARTS_QSS = """
QMainWindow, QWidget {
    background-color: #0B1513;
    color: #EDE6D3;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "FangSong", sans-serif;
    font-size: 13px;
}

QFrame#HeaderCard, QGroupBox {
    background-color: #10201C;
    border: 1px solid #2C4A40;
    border-radius: 8px;
}

QGroupBox {
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: #E3C57B;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 14px;
    padding: 0 6px;
    color: #E3C57B;
}

QLabel#TitleLabel {
    color: #E3C57B;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 1px;
}

QLabel#SubTitleLabel {
    color: #9BB3A9;
    font-size: 12px;
}

QLabel#BadgeOk {
    background-color: #183B2E;
    color: #7EE2B8;
    border: 1px solid #2E7D5E;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
}

QLabel#BadgeWarn {
    background-color: #421B1B;
    color: #FF9C9C;
    border: 1px solid #A83E3E;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
}

QLabel#BadgeInfo {
    background-color: #2A2414;
    color: #E3C57B;
    border: 1px solid #8A6F2E;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
}

QTabWidget::pane {
    border: 1px solid #2C4A40;
    border-radius: 8px;
    background-color: #0E1B18;
    top: -1px;
}

QTabBar::tab {
    background-color: #10201C;
    color: #B4C6BE;
    border: 1px solid #243E35;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 8px 18px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #162C26;
    color: #E3C57B;
    border-color: #C9A24B;
}

QTabBar::tab:hover:!selected {
    background-color: #152823;
    color: #EDE6D3;
}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTextEdit, QPlainTextEdit {
    background-color: #0B1412;
    color: #EDE6D3;
    border: 1px solid #2F5246;
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: #C9A24B;
    selection-color: #0B1513;
}

QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border: 1px solid #C9A24B;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #10201C;
    color: #EDE6D3;
    border: 1px solid #C9A24B;
    selection-background-color: #214037;
    selection-color: #E3C57B;
}

QPushButton {
    background-color: #18322B;
    color: #EDE6D3;
    border: 1px solid #355E50;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #21443B;
    border-color: #C9A24B;
    color: #F4DEA2;
}

QPushButton:pressed {
    background-color: #142A24;
}

QPushButton:disabled {
    background-color: #1A2220;
    color: #62706B;
    border-color: #2B3633;
}

QPushButton#PrimaryBtn {
    background-color: #C9A24B;
    color: #0B1513;
    border: 1px solid #E3C57B;
    font-weight: 700;
    padding: 7px 18px;
}

QPushButton#PrimaryBtn:hover {
    background-color: #DEC070;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #4B4331;
    color: #8E846C;
    border-color: #5C523D;
}

QPushButton#DangerBtn {
    background-color: #5A2424;
    color: #FFD2D2;
    border: 1px solid #9E4343;
}

QPushButton#DangerBtn:hover {
    background-color: #702D2D;
}

QTableWidget, QListWidget {
    background-color: #0B1412;
    alternate-background-color: #0F1D19;
    color: #EDE6D3;
    gridline-color: #203830;
    border: 1px solid #2A493E;
    border-radius: 5px;
    selection-background-color: #24483D;
    selection-color: #F4DEA2;
}

QHeaderView::section {
    background-color: #142822;
    color: #E3C57B;
    border: none;
    border-right: 1px solid #243F36;
    border-bottom: 1px solid #355C4F;
    padding: 6px 8px;
    font-weight: 600;
}

QScrollBar:vertical {
    background: #0B1412;
    width: 10px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #2E5246;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #C9A24B;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QStatusBar {
    background-color: #0E1B18;
    color: #9BB3A9;
    border-top: 1px solid #264138;
}
"""
