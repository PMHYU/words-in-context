import sys
from pathlib import Path

ART = (Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "app" / "art").as_posix()
PAPER, SHEET, INK, SLATE, LINE = "#F3F6FA", "#FFFFFF", "#17223B", "#55617A", "#D3DBE6"
COBALT, COBALT_DARK, WASH = "#2647C8", "#1B3599", "#E6EBFB"
MARKER, RIGHT, RIGHT_WASH, WRONG, WRONG_WASH = "#FFE45C", "#1B7146", "#E2F3EA", "#A8322B", "#FBE9E7"
READING = "'Sitka Text', 'Cambria', 'Georgia'"
PLAIN = "'Bahnschrift', 'Segoe UI'"

QSS = f"""
* {{ font-family: {PLAIN}; font-size: 15px; color: {INK}; }}
QMainWindow, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {PAPER}; border: none; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 28px; font-weight: 600; }}
QLabel#heading {{ font-size: 18px; font-weight: 600; }}
QLabel#quiet {{ color: {SLATE}; }}
QLabel#figure {{ font-size: 40px; font-weight: 600; }}
QLabel#passage {{ font-family: {READING}; font-size: 20px; }}
QLabel#stem {{ font-size: 16px; }}
QLabel#demo {{ background: {WASH}; color: {COBALT_DARK}; padding: 8px 14px; border-radius: 4px; }}
QLabel#right {{ color: {RIGHT}; font-size: 20px; font-weight: 600; }}
QLabel#wrong {{ color: {WRONG}; font-size: 20px; font-weight: 600; }}
QWidget#rail {{ background: {SHEET}; border-right: 1px solid {LINE}; }}
QPushButton#nav {{ text-align: left; padding: 11px 18px; border: none; border-left: 3px solid transparent;
                   background: transparent; color: {SLATE}; font-size: 16px; }}
QPushButton#nav:hover {{ color: {INK}; }}
QPushButton#nav:checked {{ color: {COBALT_DARK}; border-left-color: {COBALT}; background: {WASH}; font-weight: 600; }}
QPushButton#nav:focus {{ color: {COBALT_DARK}; border-left-color: {INK}; }}
QPushButton#primary {{ background: {COBALT}; color: white; border: 2px solid {COBALT}; border-radius: 6px;
                       padding: 11px 26px; font-size: 16px; font-weight: 600; }}
QPushButton#primary:hover {{ background: {COBALT_DARK}; border-color: {COBALT_DARK}; }}
QPushButton#primary:focus {{ border-color: {INK}; }}
QPushButton#primary:disabled {{ background: {LINE}; border-color: {LINE}; color: {SLATE}; }}
QPushButton#plain {{ background: transparent; border: 1px solid {LINE}; border-radius: 6px; padding: 9px 18px; }}
QPushButton#plain:hover, QPushButton#plain:focus {{ border-color: {COBALT}; }}
QPushButton#plain:disabled {{ color: #9AA5B8; }}
QPushButton#choice {{ background: {SHEET}; border: 1px solid {LINE}; border-radius: 6px; text-align: left;
                      padding: 13px 18px; font-family: {READING}; font-size: 18px; }}
QPushButton#choice:hover {{ border-color: {COBALT}; }}
QPushButton#choice:focus {{ border: 2px solid {COBALT}; padding: 12px 17px; }}
QPushButton#choice:checked {{ border: 2px solid {COBALT}; background: {WASH}; padding: 12px 17px; }}
QPushButton#choice[mark="right"] {{ border: 2px solid {RIGHT}; background: {RIGHT_WASH}; color: {INK}; padding: 12px 17px; }}
QPushButton#choice[mark="wrong"] {{ border: 2px solid {WRONG}; background: {WRONG_WASH}; color: {INK}; padding: 12px 17px; }}
QCheckBox {{ color: {SLATE}; spacing: 8px; }}
QComboBox, QSpinBox, QLineEdit {{ background: {SHEET}; border: 1px solid {LINE}; border-radius: 6px; padding: 8px 12px; }}
QComboBox:focus, QSpinBox:focus, QLineEdit:focus {{ border-color: {COBALT}; }}
QComboBox QAbstractItemView {{ background: {SHEET}; selection-background-color: {WASH}; selection-color: {INK}; }}
QTableView {{ background: {SHEET}; border: 1px solid {LINE}; gridline-color: {LINE}; selection-background-color: {WASH};
              selection-color: {INK}; }}
QHeaderView::section {{ background: {SHEET}; color: {SLATE}; border: none; border-bottom: 1px solid {LINE}; padding: 9px; }}
QProgressBar {{ background: {LINE}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {COBALT}; border-radius: 3px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 36px; }}
QScrollBar::handle:vertical:hover {{ background: {SLATE}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url("{ART}/down.svg"); width: 12px; height: 12px; }}
QSpinBox::up-button, QSpinBox::down-button {{ border: none; width: 28px; background: transparent; }}
QSpinBox::up-arrow {{ image: url("{ART}/up.svg"); width: 11px; height: 11px; }}
QSpinBox::down-arrow {{ image: url("{ART}/down.svg"); width: 11px; height: 11px; }}
QToolTip {{ background: {INK}; color: white; border: none; padding: 6px; }}
"""
