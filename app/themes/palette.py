"""One palette for panel, card and control geometry; hover never changes dimensions."""
from PySide6.QtGui import QColor, QPalette
from pathlib import Path
import sys

BLUE = dict(window='#E5F1FC',top='#FFFFFF',column='#F4F9FF',heading='#24517A',
            card='#CEE7FF',text='#214D75',editor='#FFFFFF',ink='#244563',
            button='#1684E8',border='#B3D3EE',selected='#258AF0',card_border='#AACFF0',
            orders_background='#F0F7FF',texts_background='#F0FAFC',notes_background='#FFFAEC',
            orders_accent='#237CD0',texts_accent='#168F9C',notes_accent='#B47B16')
LIGHT = dict(window='#EEF2F7',top='#FFFFFF',column='#FAFCFF',heading='#344A64',
             card='#E0EAF5',text='#304964',editor='#FFFFFF',ink='#253E58',
             button='#417FD5',border='#C7D4E4',selected='#518AE1',card_border='#BECFE2',
             orders_background='#FAFCFF',texts_background='#F4F8FC',notes_background='#F9F7F2',
             orders_accent='#537DAF',texts_accent='#4C8B91',notes_accent='#A1804E')
DARK = dict(window='#172737',top='#21364A',column='#233A50',heading='#E3F1FF',
            card='#365773',text='#F1F7FF',editor='#1B3044',ink='#E3F1FF',
            button='#83CAFF',border='#476883',selected='#8CCFFF',card_border='#587C9B',
            orders_background='#21374D',texts_background='#203B48',notes_background='#3A3540',
            orders_accent='#88C9FF',texts_accent='#78DFD5',notes_accent='#FFCF85')
SKY = dict(BLUE,window='#DCEEFF',card='#A6D8FF',button='#007FE5',selected='#1687E8',
           orders_background='#E8F4FF',texts_background='#EDFAFF',notes_background='#FFF7E1')
MINT = dict(BLUE,window='#E0F5EF',card='#AFE8D9',button='#128E80',selected='#159E90',
            orders_background='#EDF9F5',texts_background='#F2FCFA',notes_background='#FFF9E8',
            orders_accent='#268C76',texts_accent='#258A9A',border='#ACD9CE',card_border='#9FD2C3')
WARM = dict(BLUE,window='#FFF1DC',card='#FFDC9F',button='#B16B0D',selected='#DC8D23',
            orders_background='#FFF9EC',texts_background='#FFFCF5',notes_background='#FFF0E6',
            orders_accent='#AC721E',texts_accent='#3C8D96',notes_accent='#C56A45',border='#E5C99E',card_border='#E7BD7F')
PRESETS = {'海洋蓝':BLUE,'极简浅色':LIGHT,'深色':DARK,'晴空':SKY,'薄荷':MINT,'暖阳':WARM}
COLORS = ['#8DCBFF','#80E3E6','#9CE7BA','#FFE189','#FFC69B','#FFA6B7','#C5B4FF','#CDD9E9']
LABELS = dict(window='主窗口',top='顶部栏',column='栏目背景',heading='界面文字',
              orders_background='条例栏背景',texts_background='文本栏背景',notes_background='便签栏背景',
              orders_accent='条例栏强调色',texts_accent='文本栏强调色',notes_accent='便签栏强调色',
              card='默认卡片',text='卡片文字',card_border='卡片边框',editor='正文背景',ink='正文文字',
              button='按钮',border='边框分隔线',selected='选中高亮')


def palette(config):
    base = dict(PRESETS.get(config.get('theme'),BLUE))
    if config.get('theme') == '自定义':
        custom = config.get('custom')
        base.update({k:v for k,v in custom.items() if k in BLUE and isinstance(v,str) and QColor(v).isValid()})
        # The shared column control remains useful, unless individual overrides exist.
        if 'column' in custom:
            for key in ('orders_background','texts_background','notes_background'):
                if key not in custom: base[key] = base['column']
    return base


def mix(first,second,amount=.5):
    a,b = QColor(first),QColor(second)
    return QColor(round(a.red()*(1-amount)+b.red()*amount),round(a.green()*(1-amount)+b.green()*amount),
                  round(a.blue()*(1-amount)+b.blue()*amount)).name()


def luminance(color):
    c = QColor(color)
    values = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in (c.redF(),c.greenF(),c.blueF())]
    return .2126*values[0]+.7152*values[1]+.0722*values[2]


def contrast(color):
    light,dark = '#FFFFFF','#16324F'
    base = luminance(color)
    white_ratio = (1.05)/(base+.05)
    dark_value = luminance(dark)
    dark_ratio = (max(base,dark_value)+.05)/(min(base,dark_value)+.05)
    return light if white_ratio > dark_ratio else dark


def panel_colors(config,group):
    p = palette(config)
    prefix = {'orders':'orders','text_blocks':'texts','notes':'notes'}[group]
    return p[prefix+'_background'],p[prefix+'_accent']


def header_height(config):
    return max(config.get('header_height'),int(config.get('title_size')*1.34)+16)


def card_style(config,color,selected=False,hovered=False):
    p = palette(config)
    border = p['selected'] if selected else mix(color,p['card_border'],.65)
    if selected and abs(luminance(border)-luminance(color)) < .08:
        border = '#F0FAFF' if luminance(color) < .25 else '#2272C3'
    if hovered and not selected:
        border = p['button']
    return f'QWidget#card {{ background:{color}; border:2px solid {border}; border-radius:9px; }}'


def stylesheet(config):
    p = palette(config)
    hover = mix(p['top'],p['button'],.16)
    icon_root = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))/'assets/icons'
    close_icon = (icon_root/('tab-close-light.svg' if contrast(p['top'])=='#FFFFFF' else 'tab-close-dark.svg')).as_posix()
    return f'''
    QLabel#shortcutHeading {{ background:{p['top']}; color:{p['heading']}; font-weight:bold; border-radius:5px; padding:5px 9px; }}
    QLabel#shortcutKey {{ background:{p['editor']}; color:{p['ink']}; border:1px solid {p['border']}; border-radius:5px; padding:2px 7px; }}
    QWidget#settingsPage {{ background:{p['window']}; }}
    QComboBox QAbstractItemView, QFileDialog QAbstractItemView {{ background:{p['editor']}; color:{p['ink']}; selection-background-color:{p['selected']}; selection-color:{contrast(p['selected'])}; }}
    QMainWindow, QDialog {{ background:{p['window']}; color:{p['heading']}; }}
    QWidget {{ font-family:"{config.get('ui_font')}"; font-size:{config.get('ui_size')}pt; }}
    QLabel, QCheckBox, QGroupBox {{ color:{p['heading']}; }}
    QWidget#topBar {{ background:{p['top']}; border:1px solid {p['border']}; border-radius:10px; }}
    QMenuBar {{ background:transparent; color:{p['heading']}; font-size:14pt; padding:3px; spacing:4px; }}
    QMenuBar::item {{ background:{p['top']}; border:1px solid {p['border']}; border-radius:7px; padding:7px 10px; margin:1px 3px; }}
    QMenuBar::item:selected, QMenuBar::item:pressed {{ background:{hover}; border:1px solid {p['button']}; padding:7px 10px; }}
    QMenu {{ background:{p['top']}; color:{p['heading']}; border:1px solid {p['border']}; padding:5px; }}
    QMenu::item {{ padding:7px 24px; border:1px solid transparent; border-radius:4px; }}
    QMenu::item:selected {{ background:{hover}; border:1px solid {p['border']}; }}
    QPushButton, QToolButton {{ background:{p['top']}; color:{p['heading']}; border:1px solid {p['border']}; border-radius:6px; padding:5px 8px; }}
    QPushButton:hover, QToolButton:hover {{ background:{hover}; border:1px solid {p['button']}; }}
    QPushButton:pressed, QToolButton:pressed {{ background:{p['card']}; }}
    QPushButton:disabled, QToolButton:disabled {{ color:{p['border']}; }}
    QToolButton#connectButton, QToolButton#versionButton {{ font-size:12pt; padding:6px 7px; border-radius:7px; }}
    QScrollArea, QTreeWidget {{ background:transparent; border:0; outline:0; }}
    QTreeWidget::item, QTreeWidget::item:selected, QTreeWidget::item:focus {{ border:0; padding:0; background:transparent; outline:0; }}
    QTreeWidget::branch {{ background:transparent; image:none; border-image:none; }}
    QSplitter::handle {{ background:transparent; }}
    QSplitter::handle:hover {{ background:{p['border']}; }}
    QScrollBar:vertical {{ background:transparent; width:9px; margin:2px; }}
    QScrollBar::handle:vertical {{ background:{p['border']}; min-height:24px; border-radius:3px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
    QLineEdit, QPlainTextEdit, QSpinBox, QComboBox, QListWidget {{ background:{p['editor']}; color:{p['ink']}; border:1px solid {p['border']}; border-radius:5px; padding:4px; }}
    QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border:1px solid {p['button']}; }}
    QTabWidget::pane {{ border:1px solid {p['border']}; border-radius:5px; }}
    QTabBar::tab {{ font-weight:600; background:{mix(p['window'],p['column'],.35)}; color:{mix(p['heading'],p['window'],.14)}; padding:8px 12px; border:1px solid transparent; border-bottom:1px solid transparent; border-top-left-radius:6px; border-top-right-radius:6px; margin-right:4px; }}
    QTabBar::tab:!selected:hover {{ background:{mix(p['window'],p['button'],.08)}; border:1px solid {p['border']}; border-bottom:1px solid {p['border']}; }}
    QTabBar::tab:selected {{ background:{p['top']}; color:{p['heading']}; font-weight:600; border:1px solid {p['button']}; border-bottom:1px solid {p['button']}; }}
    QTabBar::close-button {{ image:url("{close_icon}"); width:16px; height:16px; subcontrol-position:right; margin-left:6px; border-radius:4px; background:transparent; }}
    QTabBar::close-button:hover {{ background:{hover}; }}
    QTabBar::close-button:pressed {{ background:{p['card']}; }}
    QLabel#transientNotice {{ background:{p['top']}; color:{p['heading']}; border:1px solid {p['border']}; border-radius:7px; padding:6px 12px; font-size:10pt; }}
    QStatusBar {{ color:{p['heading']}; }}
    '''


def widget_palette(config):
    """Also theme native viewports, popups and dialog containers outside QSS rules."""
    p = palette(config)
    result = QPalette()
    roles = dict(Window='window',WindowText='heading',Base='editor',AlternateBase='column',
                 Text='ink',Button='top',ButtonText='heading',Highlight='selected',
                 ToolTipBase='top',ToolTipText='heading',PlaceholderText='border',
                 Light='border',Midlight='column',Mid='border',Dark='window')
    for role,key in roles.items():
        result.setColor(getattr(QPalette.ColorRole,role),QColor(p[key]))
    result.setColor(QPalette.HighlightedText,QColor(contrast(p['selected'])))
    result.setColor(QPalette.Disabled,QPalette.Text,QColor(p['border']))
    result.setColor(QPalette.Disabled,QPalette.ButtonText,QColor(p['border']))
    return result
