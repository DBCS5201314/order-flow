from copy import deepcopy
import ast
import json
from pathlib import Path
import re
import pytest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication,QMessageBox,QColorDialog,QDialogButtonBox
from app.services.config import Config
from app.services.i18n import tr,EN,set_language
from app.themes.palette import COLORS,PRESETS,contrast,luminance,panel_colors,palette
from app.views.main_window import MainWindow
from app.views.settings import SettingsDialog


@pytest.fixture
def window(qtbot,tmp_path):
    config=Config(tmp_path/'cfg'); config.values['language']='zh_CN'
    w=MainWindow(config,False)
    qtbot.addWidget(w,before_close_func=lambda obj:[setattr(session.controller,'saved',deepcopy(session.controller.data)) for session in obj.sessions])
    w.show(); qtbot.wait(20)
    yield w
    for session in w.sessions:
        session.controller.saved=deepcopy(session.controller.data)
    w.close()
    set_language('zh_CN')


def settle(qtbot):
    qtbot.wait(35)


def test_live_bilingual_switch_never_translates_user_document(window,qtbot):
    w=window; c=w.controller
    w.resize(1000,700);settle(qtbot)
    assert w.brand.text()=='条理条例'
    center=w.brand.mapToGlobal(w.brand.rect().center()).x()
    a=c.add('orders',name='文件'); x=c.add('text_blocks',a,name='Settings'); n=c.add('notes',name='便签')
    c.update('text_blocks',x,'content','中文用户正文 File 😀\n保留空格  ')
    c.update('notes',n,'color','#FFA6B7')
    settle(qtbot)
    c.saved=deepcopy(c.data)
    before=deepcopy(c.data)
    history=c.history.index
    w.switch_language('en')
    assert w.brand.text()=='Order Flow'
    settle(qtbot)
    assert abs(w.brand.mapToGlobal(w.brand.rect().center()).x()-center)<=1
    assert w.file_menu.title()=='File' and w.settings_menu.title()=='Settings'
    assert w.panes['orders'].title.text()=='Orders' and w.panes['notes'].title.text()=='Notes'
    assert 'File:' in w.info.text()
    assert w.panes['orders'].cards[a].label.full=='文件'
    assert w.panes['text_blocks'].cards[x].label.full=='Settings'
    assert c.data['orders']==before['orders'] and c.data['text_blocks']==before['text_blocks'] and c.data['notes']==before['notes']
    assert not c.dirty and c.history.index==history
    assert Config(w.config.root).get('language')=='en'
    w.switch_language('zh_CN')
    assert w.brand.text()=='条理条例'
    settle(qtbot)
    assert abs(w.brand.mapToGlobal(w.brand.rect().center()).x()-center)<=1
    assert w.file_menu.title()=='文件' and w.panes['notes'].title.text()=='便签'
    assert c.data['notes']==before['notes']


def test_settings_language_preview_and_cancel_restore_ui_and_theme_keys(window,qtbot):
    w=window; dialog=SettingsDialog(w); qtbot.addWidget(dialog); dialog.show()
    choice=dialog.controls['language'][1]
    choice.setCurrentIndex(choice.findData('en')); settle(qtbot)
    assert dialog.windowTitle()=='Settings — Order Flow'
    assert dialog.tabs.tabText(0)=='Appearance' and w.file_menu.title()=='File'
    theme=dialog.controls['theme'][1]
    assert theme.currentText()=='Ocean Blue' and theme.currentData()=='海洋蓝'
    theme.setCurrentIndex(theme.findData('深色'))
    assert w.config.get('theme')=='深色' and theme.currentText()=='Midnight'
    buttons=dialog.findChild(QDialogButtonBox)
    assert buttons.button(QDialogButtonBox.Cancel).text()=='Cancel'
    dialog.reject(); settle(qtbot)
    assert w.config.get('language')=='zh_CN' and w.config.get('theme')=='海洋蓝'
    assert w.file_menu.title()=='文件' and w.language_actions['zh_CN'].isChecked()


def test_english_default_names_only_affect_new_cards(window,qtbot):
    w=window; w.switch_language('en')
    w.add_card('orders'); settle(qtbot)
    a=w.controller.selected
    assert w.controller.item('orders',a)['name']=='New Order'
    w.panes['orders'].cards[a].finish_rename()
    w.add_card('text_blocks'); settle(qtbot)
    x=w.controller.data['text_blocks'][0]['id']
    assert w.controller.item('text_blocks',x)['name']=='New Text'
    w.panes['text_blocks'].cards[x].finish_rename()
    w.switch_language('zh_CN')
    assert w.controller.item('orders',a)['name']=='New Order'
    assert w.controller.item('text_blocks',x)['name']=='New Text'


def test_separate_panel_colors_preview_and_cancel_do_not_modify_toml(window,qtbot,monkeypatch):
    w=window
    # Appearance checks compare the entire document; hold the unrelated clock still.
    monkeypatch.setattr(w.clock,'clock',lambda:0)
    w.clock.reset()
    a=w.controller.add('orders'); settle(qtbot)
    before=deepcopy(w.controller.data)
    dialog=SettingsDialog(w); qtbot.addWidget(dialog); dialog.show()
    monkeypatch.setattr(QColorDialog,'getColor',lambda *args,**kwargs:QColor('#F7E4FF'))
    dialog.choose_color('orders_background')
    assert w.config.get('theme')=='自定义'
    assert panel_colors(w.config,'orders')[0]=='#f7e4ff'
    assert panel_colors(w.config,'text_blocks')[0]!='#f7e4ff'
    assert '#f7e4ff' in w.panes['orders'].styleSheet()
    assert w.controller.data==before
    dialog.reject()
    assert panel_colors(w.config,'orders')[0]!='#f7e4ff'
    assert w.controller.data==before


def test_only_card_arrow_controls_tree_expansion(window,qtbot):
    w=window; a=w.controller.add('orders'); b=w.controller.add('orders',a); settle(qtbot)
    tree=w.panes['orders'].tree
    assert not tree.itemsExpandable() and not tree.expandsOnDoubleClick() and not tree.rootIsDecorated()
    assert tree.drawBranches.__func__.__qualname__=='DropTree.drawBranches'
    parent=w.panes['orders'].nodes[a]
    assert parent.isExpanded()
    qtbot.mouseClick(w.panes['orders'].cards[a].arrow,Qt.LeftButton); settle(qtbot)
    assert not parent.isExpanded() and w.controller.selected==a
    qtbot.mouseClick(w.panes['orders'].cards[a].arrow,Qt.LeftButton); settle(qtbot)
    assert parent.isExpanded() and w.controller.item('orders',b)
    assert not w.panes['orders'].cards[b].arrow.isEnabled()


def test_drag_handle_is_rounded_rectangle_center_left_and_only_drag_origin(window,qtbot):
    w=window; a=w.controller.add('orders'); settle(qtbot)
    card=w.panes['orders'].cards[a]; handle=card.handle
    position=handle.mapTo(card,QPoint(0,0))
    assert position.x()<=16
    assert abs(handle.geometry().center().y()-card.header.rect().center().y())<=1
    assert handle.width()>=24 and handle.height()>handle.width()
    assert handle.grab().toImage().pixelColor(12,12).name()==palette(w.config)['card'].lower()
    qtbot.mouseClick(card.label,Qt.LeftButton)
    assert handle.origin is None


def test_menu_hover_keeps_geometry_and_font_size(window,qtbot):
    w=window; menu=w.menu_bar
    rect=menu.actionGeometry(w.file_menu.menuAction())
    font=menu.font().pointSizeF()
    qtbot.mouseMove(menu,rect.center()); settle(qtbot)
    assert menu.actionGeometry(w.file_menu.menuAction())==rect
    assert menu.font().pointSizeF()==font
    assert font==14
    assert 'border:1px solid' in QApplication.instance().styleSheet()


def test_bright_presets_have_readable_card_text():
    assert len(PRESETS)>=6
    for color in COLORS:
        assert luminance(color)>.35
        bg,fg=luminance(color),luminance(contrast(color))
        assert (max(bg,fg)+.05)/(min(bg,fg)+.05)>=4.5


def test_english_delete_confirmation_and_errors(window,qtbot,monkeypatch):
    w=window; a=w.controller.add('orders',name='用户条例'); w.controller.add('text_blocks',a); settle(qtbot)
    w.switch_language('en')
    seen=[]
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:seen.append(args) or QMessageBox.No)
    w.delete_card('orders',a)
    assert seen[0][1]=='Confirm Deletion'
    assert '用户条例' in seen[0][2] and 'Descendant orders:' in seen[0][2]
    assert tr('发现重复 ID')=='Duplicate ID detected.'
    assert tr('保存失败，内存修改已保留：{v0}',v0=ValueError('无效颜色'))=='Save failed. Your edits remain in memory: Invalid color.'


def test_catalog_covers_all_wrapped_ui_strings_and_placeholders(monkeypatch):
    root=Path(__file__).resolve().parents[1]
    from app.themes.palette import LABELS
    assert set(LABELS.values()) <= set(EN)
    for source,target in EN.items():
        assert set(re.findall(r'\{v\d+\}',source))==set(re.findall(r'\{v\d+\}',target))
    original_read_text=Path.read_text
    def gbk_locale_read_text(path,encoding=None,errors=None,**kwargs):
        return original_read_text(path,encoding='gbk' if encoding is None else encoding,errors=errors,**kwargs)
    # Reproduce a Chinese Windows locale on any test host. Keep this patch scoped
    # to the source audit so it cannot affect pytest's own diagnostics.
    with monkeypatch.context() as locale_patch:
        locale_patch.setattr(Path,'read_text',gbk_locale_read_text)
        for name in ['main.py','app/views/main_window.py','app/widgets/card.py','app/widgets/panes.py']:
            tree=ast.parse((root/name).read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='tr' and node.args and isinstance(node.args[0],ast.Constant):
                    key=node.args[0].value
                    if isinstance(key,str) and re.search('[\u4e00-\u9fff]',key):
                        assert key in EN,(name,key)


def test_english_qt_file_dialog_is_localized_and_cancel_keeps_document(window,qtbot):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QFileDialog
    w=window; w.switch_language('en')
    captured=[]
    def inspect_and_close():
        for dialog in QApplication.topLevelWidgets():
            if isinstance(dialog,QFileDialog) and dialog.isVisible():
                captured.append((dialog.windowTitle(),dialog.testOption(QFileDialog.DontUseNativeDialog)))
                dialog.reject()
    QTimer.singleShot(50,inspect_and_close)
    w.open_dialog()
    assert captured==[('Open Order Flow Document',True)]
    assert w.controller.active and not w.controller.dirty


def test_reset_appearance_restores_language_and_cancel_restores_previous_choice(window,qtbot):
    w=window  # Existing Chinese choice; reset previews the new English default.
    dialog=SettingsDialog(w); qtbot.addWidget(dialog); dialog.show()
    dialog.reset_category(); settle(qtbot)
    assert w.config.get('language')=='en' and w.file_menu.title()=='File'
    assert dialog.tabs.tabText(0)=='Appearance'
    assert w.language_actions['en'].isChecked()
    dialog.reject()
    assert w.config.get('language')=='zh_CN' and w.file_menu.title()=='文件'
    assert w.language_actions['zh_CN'].isChecked()


def test_preferences_translate_only_builtin_default_names(window,qtbot):
    w=window; w.config.values['note_name']='工作便签'
    dialog=SettingsDialog(w); qtbot.addWidget(dialog); dialog.show()
    choice=dialog.controls['language'][1]
    choice.setCurrentIndex(choice.findData('en'))
    assert dialog.controls['order_name'][1].text()=='New Order'
    assert dialog.controls['text_name'][1].text()=='New Text'
    assert dialog.controls['note_name'][1].text()=='工作便签'
    assert w.config.get('order_name')=='新建条例'
    choice.setCurrentIndex(choice.findData('zh_CN'))
    assert dialog.controls['order_name'][1].text()=='新建条例'
    assert dialog.controls['note_name'][1].text()=='工作便签'
    dialog.reject()


@pytest.mark.parametrize('select_custom_first',[False,True])
def test_customizing_one_color_preserves_the_current_dark_palette(window,qtbot,monkeypatch,select_custom_first):
    w=window; w.config.values['theme']='深色'; w.apply_theme()
    before=palette(w.config)
    dialog=SettingsDialog(w); qtbot.addWidget(dialog); dialog.show()
    if select_custom_first:
        combo=dialog.controls['theme'][1]
        combo.setCurrentIndex(combo.findData('自定义'))
        assert palette(w.config)==before
    monkeypatch.setattr(QColorDialog,'getColor',lambda *args,**kwargs:QColor('#F7E4FF'))
    dialog.choose_color('orders_background')
    current=palette(w.config)
    assert current['orders_background']=='#f7e4ff'
    for key in before:
        if key!='orders_background': assert current[key]==before[key]
    dialog.reject()
    assert palette(w.config)==before


def test_wide_menu_preserves_title_center_and_side_controls(window,qtbot):
    w=window
    w.resize(1000,700)
    w.menu_bar.setStyleSheet('QMenuBar {font-size:26pt;}')
    for lang in ('en','zh_CN'):
        w.switch_language(lang,persist=False)
        settle(qtbot)
        assert w.brand.isVisible() and w.width()==1000
        assert abs(w.brand.geometry().center().x()-w.top.rect().center().x())<=1
        button=w.network_button
        assert w.menu_bar.geometry().right()<button.geometry().left()
        assert button.mapTo(w.top,button.rect().topRight()).x()<w.brand.geometry().left()
        assert w.childAt(button.mapTo(w,button.rect().center())) is button
        qtbot.mouseClick(button,Qt.LeftButton)
        assert w.network.dialog is not None and w.network.dialog.isVisible()
        w.network.dialog.close()
        assert w.brand.geometry().right()<w.info.geometry().left()
        assert w.brand.width()>=w.brand.sizeHint().width()
