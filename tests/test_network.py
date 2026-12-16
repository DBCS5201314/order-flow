from copy import deepcopy
import json
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog
from app.models.document import blank,uid
from app.network.room import RoomHost,RoomClient,wire,MAX_MESSAGE
from app.network.security import parse_invite,certificate
from app.services.config import Config
from app.storage.toml_store import read
from app.views.main_window import MainWindow


def document():
    data=blank();root=uid();a,b=uid(),uid()
    data['orders']=[dict(id=root,name='Shared',expanded=True)]
    data['text_blocks']=[dict(id=i,order_id=root,name=n,content='',expanded=True) for i,n in [(a,'First'),(b,'Second')]]
    return data


@pytest.fixture(scope='session')
def material():return certificate()


@pytest.fixture
def room(qtbot,material):
    host=RoomHost(document(),'Host','test-password','edit',True)
    host.listen(0,'127.0.0.1',material);clients=[]
    def join(name='Guest',password='test-password',invite=None):
        client=RoomClient();clients.append(client);client.failures=[];client.messages=[]
        client.failure.connect(client.failures.append);client.state.connect(client.messages.append)
        client.join(invite or host.invite(),name,password)
        return client
    yield host,join
    for client in clients:client.stop()
    host.stop();qtbot.wait(50)


def ready(qtbot,client):qtbot.waitUntil(lambda:client.ready,timeout=5000)

def lock(qtbot,host,client,ident):
    client.send(dict(type='lock',group='text_blocks',card=ident))
    qtbot.waitUntil(lambda:host.locks.get(('text_blocks',ident))==client.ident,timeout=3000)
    qtbot.waitUntil(lambda:any(x['card']==ident for x in client.messages[-1]['locks']),timeout=3000)


def test_encrypted_auth_members_and_initial_snapshot(room,qtbot):
    host,join=room;a=join('Alice');b=join('Bob');ready(qtbot,a);ready(qtbot,b)
    qtbot.waitUntil(lambda:len(a.messages[-1]['members'])==3)
    assert len(host.members)==3 and a.messages[-1]['data']==host.data
    assert a.socket.sslConfiguration().peerCertificate().digest().size()>0
    assert {x['name'] for x in a.messages[-1]['members']}=={'Host','Alice','Bob'}


def test_wrong_password_receives_no_project(room,qtbot):
    host,join=room;client=join(password='wrong-password')
    qtbot.waitUntil(lambda:bool(client.failures),timeout=5000)
    assert not client.ready and not client.messages and len(host.members)==1


def test_wrong_fingerprint_refused(room,qtbot):
    host,join=room;client=join(invite=host.invite().split('#')[0]+'#'+'0'*64)
    qtbot.waitUntil(lambda:bool(client.failures),timeout=5000)
    assert not client.ready and not client.messages and len(host.members)==1


@pytest.mark.parametrize('link',['ws://127.0.0.1:1/#'+'a'*64,'wss://8.8.8.8:1/#'+'a'*64,
    'wss://127.0.0.1:1/','wss://user:secret@127.0.0.1:1/#'+'a'*64,'wss://localhost:1/#'+'a'*64])
def test_invalid_or_public_invites_do_not_open_socket(link):
    with pytest.raises(ValueError):parse_invite(link)


def test_exclusive_locks_and_parallel_different_cards(room,qtbot):
    host,join=room;a=join('A');b=join('B');ready(qtbot,a);ready(qtbot,b)
    first,second=[x['id'] for x in host.data['text_blocks']]
    lock(qtbot,host,a,first);results=[];b.lock_result.connect(lambda g,i,ok:results.append(ok))
    b.send(dict(type='lock',group='text_blocks',card=first));qtbot.waitUntil(lambda:bool(results));assert results==[False]
    lock(qtbot,host,b,second)
    a.edit('text_blocks',first,'content','','one');b.edit('text_blocks',second,'content','','two')
    qtbot.waitUntil(lambda:all(x['content'] for x in host.data['text_blocks']))
    qtbot.waitUntil(lambda:not a.pending and not b.pending)
    assert [x['content'] for x in host.data['text_blocks']]==['one','two']


def test_server_checks_locks_even_when_client_forges_edit(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);ident=host.data['text_blocks'][0]['id']
    client.edit('text_blocks',ident,'content','','forged')
    qtbot.waitUntil(lambda:bool(client.rejected))
    assert host.data['text_blocks'][0]['content']==''


def test_stale_value_rejected_and_repeated_operation_not_applied_twice(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);ident=host.data['text_blocks'][0]['id'];lock(qtbot,host,client,ident)
    client.edit('text_blocks',ident,'content','','accepted');command=deepcopy(next(iter(client.pending.values())))
    qtbot.waitUntil(lambda:not client.pending);revision=host.revision
    client.send(command);qtbot.wait(100);assert host.revision==revision
    client.edit('text_blocks',ident,'content','','stale');qtbot.waitUntil(lambda:bool(client.rejected))
    assert host.data['text_blocks'][0]['content']=='accepted'


def test_permission_change_clears_locks_and_readonly_is_enforced(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);ident=host.data['text_blocks'][0]['id'];lock(qtbot,host,client,ident)
    host.permissions(mode='view',allow_export=False)
    client.edit('text_blocks',ident,'content','','denied');qtbot.waitUntil(lambda:bool(client.rejected))
    assert not host.locks and host.data['text_blocks'][0]['content']==''
    assert client.messages[-1]['allow_export'] is False


def test_disconnect_releases_locks_and_roster(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);ident=host.data['text_blocks'][0]['id'];lock(qtbot,host,client,ident)
    client.stop();qtbot.waitUntil(lambda:not host.locks and len(host.members)==1)


def test_busy_host_defers_in_order_instead_of_losing_edits(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);ident=host.data['text_blocks'][0]['id'];lock(qtbot,host,client,ident)
    busy=[True];host.accept_edits=lambda:not busy[0]
    client.edit('text_blocks',ident,'content','','first');client.edit('text_blocks',ident,'content','first','second')
    qtbot.waitUntil(lambda:len(host.deferred)==2);assert host.data['text_blocks'][0]['content']==''
    busy[0]=False;qtbot.waitUntil(lambda:not client.pending)
    assert host.data['text_blocks'][0]['content']=='second' and not client.rejected


def test_presence_is_semantic_and_viewers_do_not_broadcast_in_sharing(room,qtbot):
    host,join=room;a=join('A');b=join('B');ready(qtbot,a);ready(qtbot,b);seen=[];b.presence.connect(seen.append)
    ident=host.data['text_blocks'][0]['id']
    a.send(dict(type='presence',group='text_blocks',card=ident,cursor=0,anchor=0,mouse=0))
    qtbot.waitUntil(lambda:bool(seen));assert seen[-1]['id']==a.ident and seen[-1]['mouse']==0
    host.permissions(mode='view');qtbot.wait(100);seen.clear()
    a.send(dict(type='presence',group='text_blocks',card=ident,cursor=1,anchor=0));qtbot.wait(150)
    assert seen==[]


def test_malformed_peer_does_not_stop_room(room,qtbot):
    host,join=room;a=join('A');b=join('B');ready(qtbot,a);ready(qtbot,b)
    a.socket.sendTextMessage('[]');qtbot.waitUntil(lambda:not a.ready)
    assert host.server.isListening() and b.ready


def test_wire_size_is_bounded():
    with pytest.raises(ValueError):wire({'text':'x'*(MAX_MESSAGE+1)})


@pytest.fixture
def windows(qtbot,tmp_path,material):
    instances=[]
    def clean(w):
        for session in w.sessions:
            session.controller.dirty_handler=None;session.controller.saved=deepcopy(session.controller.data)
        w.network.stop()
    def make(name):
        config=Config(tmp_path/name);config.values['language']='zh_CN'
        w=MainWindow(config,False);qtbot.addWidget(w,before_close_func=clean);w.show();instances.append(w);return w
    host=make('host');host.controller.load(document());qtbot.wait(30)
    server=host.network.host_room(host.session,'Host','test-password','edit',True,0,material)
    def join(name='Guest',private=False):
        w=make(name)
        if private:w.controller.add('notes',name='PRIVATE')
        w.network.join_room(server.invite(),name,'test-password')
        qtbot.waitUntil(lambda:w.network.session is not None,timeout=5000);return w
    yield host,join
    for w in reversed(instances):clean(w);w.close()
    qtbot.wait(50)


def acquire_ui(qtbot,guest,ident):
    guest.network.request_lock(('text_blocks',ident),lambda:None)
    qtbot.waitUntil(lambda:guest.network.locks.get(('text_blocks',ident))==guest.network.ident)


def test_shared_tab_keeps_private_documents_and_syncs_only_selected_project(windows,qtbot):
    host,join=windows;guest=join(private=True);assert len(guest.sessions)==2
    private=guest.sessions[0];assert private.controller.data['notes'][0]['name']=='PRIVATE'
    ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','共同编辑 😀')
    qtbot.waitUntil(lambda:host.controller.item('text_blocks',ident)['content']=='共同编辑 😀' and not guest.network.client.pending)
    assert not host.controller.data['notes'] and private.controller.data['notes'][0]['name']=='PRIVATE'
    assert guest.store.path is None and not guest.controller.dirty


def test_readonly_permissions_apply_to_controller_and_widgets(windows,qtbot):
    host,join=windows;guest=join();host.network.host.permissions(mode='view',allow_export=False)
    qtbot.waitUntil(lambda:guest.network.mode=='view');before=deepcopy(guest.controller.data)
    ident=guest.controller.data['text_blocks'][0]['id']
    guest.controller.update('text_blocks',ident,'content','blocked');guest.controller.add('notes',name='blocked')
    assert guest.controller.data==before and guest.panes['text_blocks'].cards[ident].editor.isReadOnly()
    assert not guest.panes['notes'].plus.isEnabled() and not guest.export_config() and not guest.export_markdown()


def test_host_cannot_delete_subtree_while_member_edits(windows,qtbot):
    host,join=windows;guest=join();root=host.controller.data['orders'][0]['id'];ident=host.controller.data['text_blocks'][0]['id']
    acquire_ui(qtbot,guest,ident);before=deepcopy(host.controller.data)
    host.controller.delete('orders',root)
    assert host.controller.data==before


def test_undo_never_overwrites_another_members_later_change(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','guest');qtbot.waitUntil(lambda:not guest.network.client.pending)
    guest.network.release('text_blocks',ident);qtbot.waitUntil(lambda:('text_blocks',ident) not in host.network.locks)
    host.controller.update('text_blocks',ident,'content','host later');host.network.publish()
    qtbot.waitUntil(lambda:guest.controller.item('text_blocks',ident)['content']=='host later')
    guest.controller.undo();assert guest.controller.item('text_blocks',ident)['content']=='host later'


def test_permission_race_preserves_unsynced_draft_and_can_save_copy(windows,qtbot,tmp_path,monkeypatch):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','UNSYNCED')
    host.network.host.permissions(mode='view',allow_export=False)
    qtbot.waitUntil(lambda:guest.network.draft is not None)
    assert guest.network.draft['text_blocks'][0]['content']=='UNSYNCED'
    assert host.controller.item('text_blocks',ident)['content']==''
    target=tmp_path/'draft.ofd';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    assert guest.save() and read(target)[0]['text_blocks'][0]['content']=='UNSYNCED'
    assert guest.store.path is None and guest.safety.candidates()
    markdown=tmp_path/'draft.md';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(markdown),''))
    assert guest.export_markdown() and 'UNSYNCED' in markdown.read_text(encoding='utf-8')


def test_host_save_busy_queue_reaches_controller_after_save_finishes(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    host.io_busy=True;guest.controller.update('text_blocks',ident,'content','queued')
    qtbot.waitUntil(lambda:bool(host.network.host.deferred));assert host.controller.item('text_blocks',ident)['content']==''
    host.io_busy=False;qtbot.waitUntil(lambda:host.controller.item('text_blocks',ident)['content']=='queued')


def test_disconnect_retains_draft_and_rejoin_opens_new_tab(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    host.io_busy=True;guest.controller.update('text_blocks',ident,'content','offline draft');old=guest.session
    qtbot.waitUntil(lambda:bool(host.network.host.deferred));guest.network.client.socket.abort()
    qtbot.waitUntil(lambda:old.network_role=='disconnected');assert old.controller.item('text_blocks',ident)['content']=='offline draft'
    guest.network.stop();host.io_busy=False
    guest.network.join_room(host.network.host.invite(),'Rejoined','test-password')
    qtbot.waitUntil(lambda:guest.network.session is not None)
    assert guest.network.session is not old and old in guest.sessions and old.network_draft['text_blocks'][0]['content']=='offline draft'


def test_presence_names_badges_and_local_view_are_independent(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    qtbot.waitUntil(lambda:host.panes['text_blocks'].cards[ident].presence_label.text()=='Guest')
    guest.controller.expand('text_blocks',ident,False);qtbot.wait(50)
    assert host.controller.item('text_blocks',ident)['expanded'] is True
    guest.network.client.send(dict(type='presence',group='text_blocks',card=ident,cursor=0,anchor=0,mouse=0))
    qtbot.waitUntil(lambda:guest.network.ident in host.network.presences)
    assert host.network.members[guest.network.ident]['name']=='Guest'


def test_lock_colors_remain_unique_after_a_member_leaves(room,qtbot):
    host,join=room;a=join('A');b=join('B');ready(qtbot,a);ready(qtbot,b)
    a.stop();qtbot.waitUntil(lambda:len(host.members)==2)
    c=join('C');ready(qtbot,c)
    assert len({m['color'] for m in host.members.values()})==3


def test_presence_does_not_enter_document_or_history(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id']
    before=deepcopy(host.controller.data);history=host.controller.history.index
    guest.network.client.send(dict(type='presence',group='text_blocks',card=ident,cursor=0,anchor=0))
    qtbot.waitUntil(lambda:guest.network.ident in host.network.presences)
    assert host.controller.data==before and host.controller.history.index==history


def test_editor_focus_and_cursor_survive_remote_structure_changes(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.activateWindow();editor=guest.panes['text_blocks'].cards[ident].editor;editor.setFocus();editor.setPlainText('abcdef')
    cursor=editor.textCursor();cursor.setPosition(3);editor.setTextCursor(cursor)
    qtbot.waitUntil(lambda:not guest.network.client.pending)
    host.controller.add('notes',name='new note');host.network.publish()
    qtbot.waitUntil(lambda:bool(guest.controller.data['notes']))
    current=guest.panes['text_blocks'].cards[ident].editor
    assert current.hasFocus() and current.textCursor().position()==3
    assert guest.network.locks.get(('text_blocks',ident))==guest.network.ident


def test_uncommitted_name_is_preserved_when_permission_revoked(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    card=guest.panes['text_blocks'].cards[ident];card.rename();card.name_edit.setText('unsent title')
    host.network.host.permissions(member=guest.network.ident,role='viewer')
    qtbot.waitUntil(lambda:guest.network.draft is not None)
    assert guest.network.draft['text_blocks'][0]['name']=='unsent title'
    assert card.name_edit.isReadOnly()


def test_private_tabs_remain_editable_and_do_not_gain_room_permissions(windows,qtbot):
    host,join=windows;guest=join(private=True);shared=guest.session
    host.network.host.permissions(mode='view',allow_export=False);qtbot.waitUntil(lambda:guest.network.mode=='view')
    guest.tabs.setCurrentIndex(0);before=len(guest.controller.data['notes']);guest.controller.add('notes',name='private edit')
    assert len(guest.controller.data['notes'])==before+1 and guest.network.can_export()
    assert shared.controller.data['notes']==[]


def test_network_dialog_translates_without_moving_brand(windows,qtbot):
    host,join=windows;guest=join();host.network.show();dialog=host.network.dialog
    before=host.brand.geometry().center().x();host.switch_language('en',persist=False)
    assert dialog.windowTitle()=='Connect' and dialog.tabs.tabText(2)=='Members'
    assert dialog.members.headerItem().text(0)=='Member'
    assert host.network_action.text()=='Connect · 2' and host.brand.geometry().center().x()==before
    dialog.close()


def test_three_separate_processes_converge_on_same_project(tmp_path):
    from scripts.network_process_probe import run
    result=run(tmp_path/'probe.json')
    assert result['status']=='passed' and len({v['pid'] for v in result['processes'].values()})==3


def test_exceeding_room_limit_ends_room_without_losing_host_edit(windows,qtbot,monkeypatch):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id']
    import app.network.room as module
    monkeypatch.setattr(module,'MAX_PROJECT',1000)
    value='retained '*300
    host.controller.update('text_blocks',ident,'content',value);host.network.publish()
    qtbot.waitUntil(lambda:guest.session.network_role=='disconnected')
    assert host.network.host is None and host.session.network_role is None
    assert host.controller.item('text_blocks',ident)['content']==value


def test_shared_copy_cannot_overwrite_bundled_tutorial(windows,monkeypatch):
    from app.services.tutorials import tutorial_path
    host,join=windows;guest=join();resource=tutorial_path('en');original=resource.read_bytes()
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(resource),''))
    assert not guest.save() and resource.read_bytes()==original


def test_opening_network_button_does_not_listen_or_connect(qtbot,tmp_path,monkeypatch):
    def unexpected(*args,**kwargs):raise AssertionError('No network before submitting create/join')
    monkeypatch.setattr(RoomHost,'listen',unexpected);monkeypatch.setattr(RoomClient,'join',unexpected)
    window=MainWindow(Config(tmp_path/'offline'),False);qtbot.addWidget(window);window.show()
    window.network_action.trigger();qtbot.wait(30)
    assert window.network.dialog is not None and window.network.host is None and window.network.client is None
    window.network.dialog.close();window.close()


def test_unconfirmed_undo_also_retains_draft(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','accepted');qtbot.waitUntil(lambda:not guest.network.client.pending)
    guest.controller.undo();host.network.host.permissions(mode='view')
    qtbot.waitUntil(lambda:guest.network.draft is not None)
    assert guest.network.draft['text_blocks'][0]['content']==''
    assert host.controller.item('text_blocks',ident)['content']=='accepted'


# 2.1: room UI, status, ephemeral chat, and unread change navigation.
def test_chat_relay_uses_authenticated_identity_and_does_not_touch_project(room,qtbot):
    host,join=room;a=join('Alice');b=join('Bob');ready(qtbot,a);ready(qtbot,b)
    messages=[];a.chat.connect(messages.append);other=[];b.chat.connect(other.append)
    original=deepcopy(host.data);revision=host.revision
    a.send(dict(type='chat',text='<b>Hello</b> 你好',sender=host.host_id,name='Forged'))
    qtbot.waitUntil(lambda:bool(messages) and bool(other))
    assert messages[0]==other[0] and messages[0]['sender']==a.ident and messages[0]['name']=='Alice'
    assert messages[0]['text']=='<b>Hello</b> 你好' and host.data==original and host.revision==revision
    # A newly joined member receives no earlier room conversation.
    late=join('Late');history=[];late.chat.connect(history.append);ready(qtbot,late);qtbot.wait(40)
    assert not history


def test_readonly_members_can_chat_but_cannot_modify_document(room,qtbot):
    host,join=room;host.permissions(mode='view');a=join();ready(qtbot,a)
    messages=[];host.chat.connect(messages.append);a.send(dict(type='chat',text='Review suggestion'))
    qtbot.waitUntil(lambda:bool(messages))
    assert messages[0]['sender']==a.ident and not host.editable(a.ident)


def test_chat_length_and_rate_errors_keep_connection_usable(room,qtbot):
    host,join=room;a=join();ready(qtbot,a);received=[];host.chat.connect(received.append)
    errors=[];a.failure.connect(errors.append)
    a.send(dict(type='chat',text='x'*2001));qtbot.waitUntil(lambda:bool(errors));assert not received and a.ready
    for i in range(6):a.send(dict(type='chat',text=str(i)))
    qtbot.waitUntil(lambda:len(errors)>=2)
    assert len(received)==5 and a.ready
    assert host.data['text_blocks'][0]['content']==''


def test_chat_ui_is_plaintext_bounded_and_session_only(windows,qtbot):
    host,join=windows;guest=join();host.network.show();d=host.network.dialog
    original=deepcopy(host.controller.data);history=host.controller.history.index
    guest.network.send_chat('<img src=x> & hello');qtbot.waitUntil(lambda:bool(host.network.chat_messages))
    assert host.network.chat_unread==1 and '<img src=x>' in d.chat_history.toPlainText()
    d.tabs.setCurrentIndex(3);assert host.network.chat_unread==0
    for i in range(205):
        host.network.received_chat(dict(id=str(i),sender='test',name='Test',color='#2879C7',time='12:00',text=str(i)))
    assert len(host.network.chat_messages)==200 and host.network.chat_messages[0]['text']=='5'
    assert host.controller.data==original and host.controller.history.index==history
    host.network.stop();assert not host.network.chat_messages and host.network.chat_unread==0
    d.close()


def test_remote_unread_change_is_local_and_can_be_navigated(windows,qtbot):
    host,join=windows;guest=join();ident=host.controller.data['text_blocks'][0]['id'];key=('text_blocks',ident)
    acquire_ui(qtbot,guest,ident);guest.controller.update('text_blocks',ident,'content','Remote change')
    qtbot.waitUntil(lambda:key in host.network.unread)
    assert key not in guest.network.unread and host.panes['text_blocks'].cards[ident].unread_label.isVisible()
    original=deepcopy(host.controller.data);history=host.controller.history.index
    host.network.show()
    host.network.next_unread();host.network.dialog.close();assert key not in host.network.unread
    assert host.controller.data==original and host.controller.history.index==history


def test_initial_snapshot_and_own_ack_do_not_create_unread_changes(windows,qtbot):
    host,join=windows;guest=join();assert not guest.network.unread
    ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','Own edit')
    qtbot.waitUntil(lambda:not guest.network.client.pending)
    assert not guest.network.unread
    # A host update to a second card is still marked even while this card has local edits.
    second=host.controller.data['text_blocks'][1]['id']
    host.controller.update('text_blocks',second,'content','Other card');host.network.publish()
    qtbot.waitUntil(lambda:('text_blocks',second) in guest.network.unread)


def test_synced_and_saved_are_separate_and_broadcast_after_real_save(windows,qtbot,tmp_path,monkeypatch):
    host,join=windows;guest=join();assert guest.network.host_saved is False
    target=tmp_path/'shared.ofd';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    assert host.save();qtbot.waitUntil(lambda:guest.network.host_saved is True)
    ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','Synced but unsaved')
    qtbot.waitUntil(lambda:not guest.network.client.pending and guest.network.host_saved is False)
    connection,sync,saved=guest.network.status_lines()
    assert sync=='修改已同步' and saved=='房主有尚未保存的修改'
    assert host.save();qtbot.waitUntil(lambda:guest.network.host_saved is True)
    assert read(target)[0]['text_blocks'][0]['content']=='Synced but unsaved'


def test_disconnected_status_never_says_changes_are_synced(windows,qtbot):
    host,join=windows;guest=join();guest.network.client.socket.abort()
    qtbot.waitUntil(lambda:guest.session.network_role=='disconnected')
    connection,sync,saved=guest.network.status_lines()
    assert '中断' in connection and sync!='修改已同步'


def test_network_guide_and_style_follow_preferences(windows,qtbot):
    host,join=windows;host.network.show();d=host.network.dialog
    assert d.tabs.count()==5 and d.tabs.tabText(4)=='联机指南' and not d.styleSheet()
    assert all(d.tabs.widget(i).widget().objectName()=='settingsPage' for i in range(5))
    host.switch_language('en',persist=False)
    assert d.tabs.tabText(3)=='Room chat' and d.tabs.tabText(4)=='Connection guide'
    host.config.values['theme']='深色';host.apply_theme();d.refresh()
    from app.themes.palette import palette
    assert palette(host.config)['editor'] in d.members.styleSheet()
    d.close()


def test_f8_peek_preserves_editor_focus_release_and_escape_never_open_management(qtbot,tmp_path,monkeypatch):
    w=MainWindow(Config(tmp_path/'peek'),False);qtbot.addWidget(w);w.show();w.controller.load(document());qtbot.wait(40)
    monkeypatch.setattr(w,'isActiveWindow',lambda:True)
    editor=w.panes['text_blocks'].cards[w.controller.data['text_blocks'][0]['id']].editor
    editor.setFocus();qtbot.wait(20);before=w.splitter.geometry();focus=w.focusWidget()
    qtbot.keyPress(editor,Qt.Key_F8)
    assert w.network_peek.frame.isVisible() and w.network.dialog is None and w.focusWidget() is focus
    assert w.splitter.geometry()==before and w.network.host is None and w.network.client is None
    qtbot.keyRelease(editor,Qt.Key_F8)
    assert not w.network_peek.frame.isVisible() and w.network.dialog is None
    assert editor.toPlainText()=='' and not w.controller.dirty
    qtbot.keyPress(editor,Qt.Key_F8);qtbot.keyClick(editor,Qt.Key_Escape)
    qtbot.keyRelease(editor,Qt.Key_F8)
    assert not w.network_peek.frame.isVisible() and w.network.dialog is None
    # The mouse button is now only a normal management entry point.
    button=w.network_button
    point=button.rect().center()
    assert w.childAt(button.mapTo(w,point)) is button
    qtbot.mousePress(button,Qt.LeftButton,pos=point);qtbot.wait(360)
    assert not w.network_peek.frame.isVisible()
    qtbot.mouseRelease(button,Qt.LeftButton,pos=point)
    assert w.network.dialog is not None and not w.network_peek.frame.isVisible()
    w.network.dialog.close()


def test_f8_peek_cancels_when_window_deactivates(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    w=MainWindow(Config(tmp_path/'peek-deactivate'),False);qtbot.addWidget(w);w.show()
    monkeypatch.setattr(w,'isActiveWindow',lambda:True)
    qtbot.keyPress(w,Qt.Key_F8)
    assert w.network_peek.frame.isVisible()
    QApplication.sendEvent(w,QEvent(QEvent.WindowDeactivate))
    assert not w.network_peek.frame.isVisible() and not w.network_peek.pressed
    qtbot.keyRelease(w,Qt.Key_F8);assert w.network.dialog is None


@pytest.mark.parametrize('width',[800,1000])
def test_f8_peek_is_centered_beneath_title_and_tracks_window_move(qtbot,tmp_path,monkeypatch,width):
    from PySide6.QtCore import QRect,QPoint
    w=MainWindow(Config(tmp_path/'center'),False);qtbot.addWidget(w);w.resize(width,600);w.show();w.update_info();qtbot.wait(30)
    monkeypatch.setattr(w,'isActiveWindow',lambda:True)
    qtbot.keyPress(w,Qt.Key_F8);frame=w.network_peek.frame
    def positioned():
        anchor=w.brand if w.brand.isVisible() else w.top
        center=anchor.mapToGlobal(anchor.rect().center()).x()
        bounds=w.screen().availableGeometry().adjusted(6,6,-6,-6)
        actual=frame.geometry();assert bounds.contains(actual)
        # A tooltip near a screen edge must remain visible, even when its title
        # center is outside the range that can accommodate the whole tooltip.
        desired=QRect(actual);desired.moveCenter(QPoint(center,actual.center().y()))
        if desired.left()<bounds.left():assert actual.left()==bounds.left()
        elif desired.right()>bounds.right():assert actual.right()==bounds.right()
        else:assert abs(actual.center().x()-center)<=1
        assert frame.y()>w.top.mapToGlobal(w.top.rect().bottomLeft()).y()
    qtbot.waitUntil(positioned,timeout=2000)
    original=frame.pos();w.move(w.x()+20,w.y()+25)
    qtbot.waitUntil(lambda:frame.pos()!=original,timeout=2000)
    qtbot.waitUntil(positioned,timeout=2000)
    qtbot.keyRelease(w,Qt.Key_F8)
    assert not frame.isVisible()


@pytest.mark.parametrize('center,below,screen,expected',[
    (400,100,(0,0,800,600),(211,100)),       # ordinary centered placement
    (613,103,(0,0,800,600),(414,103)),       # reported Windows offscreen edge
    (100,103,(0,0,800,600),(6,103)),         # left edge
    (-1000,100,(-1280,0,1280,720),(-1189,100)), # centered on a left monitor
    (-30,100,(-1280,0,1280,720),(-386,100)), # that monitor's right edge
    (400,580,(0,0,800,600),(211,514)),       # bottom edge
    (400,-20,(0,0,800,600),(211,6)),         # top edge
])
def test_f8_placement_centers_or_clamps_to_inclusive_screen_bounds(center,below,screen,expected):
    from PySide6.QtCore import QRect,QSize,QPoint
    from app.widgets.network_info import peek_position
    available=QRect(*screen);size=QSize(380,80)
    actual=peek_position(center,below,size,available)
    assert actual==QPoint(*expected)
    assert available.adjusted(6,6,-6,-6).contains(QRect(actual,size))
    if expected[0] not in (6,414,-386):
        assert abs(QRect(actual,size).center().x()-center)<=1


def test_f8_auto_repeat_does_not_flicker_or_reopen_after_escape(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    w=MainWindow(Config(tmp_path/'repeat'),False);qtbot.addWidget(w);w.show()
    monkeypatch.setattr(w,'isActiveWindow',lambda:True)
    qtbot.keyPress(w,Qt.Key_F8)
    for _ in range(5):
        QApplication.sendEvent(w,QKeyEvent(QEvent.KeyRelease,Qt.Key_F8,Qt.NoModifier,'',True,1))
        assert w.network_peek.frame.isVisible()
        QApplication.sendEvent(w,QKeyEvent(QEvent.KeyPress,Qt.Key_F8,Qt.NoModifier,'',True,1))
    qtbot.keyClick(w,Qt.Key_Escape)
    QApplication.sendEvent(w,QKeyEvent(QEvent.KeyPress,Qt.Key_F8,Qt.NoModifier,'',True,1))
    assert not w.network_peek.frame.isVisible()
    qtbot.keyRelease(w,Qt.Key_F8);qtbot.keyPress(w,Qt.Key_F8)
    assert w.network_peek.frame.isVisible()
    qtbot.keyRelease(w,Qt.Key_F8);assert not w.network_peek.frame.isVisible()


def test_f8_does_not_open_peek_in_another_window_or_with_modifiers(qtbot,tmp_path,monkeypatch):
    one=MainWindow(Config(tmp_path/'one'),False);two=MainWindow(Config(tmp_path/'two'),False)
    for w in (one,two):qtbot.addWidget(w);w.show();monkeypatch.setattr(w,'isActiveWindow',lambda:True)
    qtbot.keyPress(two,Qt.Key_F8)
    assert two.network_peek.frame.isVisible() and not one.network_peek.frame.isVisible()
    qtbot.keyRelease(two,Qt.Key_F8)
    qtbot.keyPress(two,Qt.Key_F8,Qt.ShiftModifier)
    assert not two.network_peek.frame.isVisible()
    qtbot.keyRelease(two,Qt.Key_F8,Qt.ShiftModifier)


def test_protocol_mismatch_is_reported_before_joining(qtbot):
    from app.network.room import wire,PROTOCOL
    c=RoomClient();errors=[];c.failure.connect(errors.append)
    c._receive(wire(dict(type='challenge',protocol=PROTOCOL-1,salt='unused',nonce='unused')))
    assert errors==['联机协议版本不同，请所有成员更新到同一版本。'] and not c.ready


def test_all_network_labels_and_placeholders_have_english_catalog_entries():
    import ast,re
    from pathlib import Path
    from app.services.i18n import EN
    for name in ['app/views/network.py','app/widgets/network_info.py','app/network/coordinator.py','app/network/room.py']:
        tree=ast.parse(Path(name).read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id in ('label','tr','bind'):
                index=2 if node.func.id=='bind' else 0
                if len(node.args)>index and isinstance(node.args[index],ast.Constant):
                    value=node.args[index].value
                    if isinstance(value,str) and re.search('[\u4e00-\u9fff]',value):assert value in EN,value
    assert EN['联机']=='Connect'
    for key in ['房间聊天','联机指南','房间设置','输入消息，按 Enter 发送','查看未读修改（{v0}）']:
        assert not re.search('[\u4e00-\u9fff]',EN[key])


@pytest.mark.parametrize('operation',['all','appearance'])
def test_reset_preferences_retranslates_connect_and_open_room(windows,qtbot,operation):
    from app.views.settings import SettingsDialog
    host,join=windows;join();host.network.show();d=host.network.dialog
    settings=SettingsDialog(host);qtbot.addWidget(settings);settings.show()
    assert host.network_action.text()=='联机 · 2'
    if operation=='all':settings.reset_all()
    else:settings.tabs.setCurrentIndex(0);settings.reset_category()
    assert host.config.get('language')=='en' and host.network_action.text()=='Connect · 2'
    assert d.tabs.tabText(3)=='Room chat' and d.tabs.tabText(4)=='Connection guide'
    settings.reject()
    assert host.network_action.text()=='联机 · 2' and d.tabs.tabText(4)=='联机指南'
    d.close()


def test_shared_autosave_paused_private_autosave_recovery_and_manual_save_work(windows,qtbot,tmp_path,monkeypatch):
    host,join=windows;guest=join();shared=host.session
    target=tmp_path/'shared.ofd';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    assert host.save();qtbot.waitUntil(lambda:guest.network.host_saved is True);original=target.read_bytes()
    host.prepare_tab();private=host.session;assert private is not shared
    note=private.controller.add('notes');data=private.store.save(private.controller.data,tmp_path/'private.ofd')
    private.controller.data=data;private.controller.saved=deepcopy(data)
    private.controller.update('notes',note,'content','Private autosave')
    ident=shared.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','Remote change awaiting review')
    qtbot.waitUntil(lambda:guest.network.host_saved is False and not guest.network.client.pending)
    host.config.values.update(autosave=True,autosave_minutes=1,recovery=True)
    shared.last_autosave=private.last_autosave=0;shared.last_recovery=private.last_recovery=0
    host.tick()
    assert target.read_bytes()==original and shared.controller.dirty and host.session is private
    assert read(private.store.path)[0]['notes'][0]['content']=='Private autosave'
    assert host.config.get('autosave') is True and guest.network.host_saved is False
    recovery=next(path for path in host.safety.candidates() if path.stem==shared.recovery_key)
    assert host.safety.read_recovery(recovery)[0]['text_blocks'][0]['content']=='Remote change awaiting review'
    host.tabs.setCurrentIndex(host.sessions.index(shared));assert host.save()
    qtbot.waitUntil(lambda:guest.network.host_saved is True)
    assert read(target)[0]['text_blocks'][0]['content']=='Remote change awaiting review'


@pytest.mark.parametrize('mode',['edit','view'])
def test_host_never_autosaves_shared_project_even_with_preference_enabled(windows,qtbot,tmp_path,monkeypatch,mode):
    host,join=windows;host.network.host.permissions(mode=mode)
    target=tmp_path/'protected.ofd';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    assert host.save();original=target.read_bytes()
    ident=host.controller.data['text_blocks'][0]['id'];host.controller.update('text_blocks',ident,'content','Not approved for disk')
    host.config.values.update(autosave=True,autosave_minutes=1);host.session.last_autosave=0
    for _ in range(3):host.tick()
    assert target.read_bytes()==original and host.controller.dirty and host.config.get('autosave') is True


@pytest.mark.parametrize('disconnect',[False,True])
def test_guest_and_disconnected_drafts_are_not_autosaved_to_existing_path(windows,qtbot,tmp_path,disconnect):
    host,join=windows;guest=join();session=guest.session
    path=tmp_path/'received.ofd';session.store.save(session.controller.data,path);original=path.read_bytes()
    ident=host.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    host.io_busy=True;guest.controller.update('text_blocks',ident,'content','Pending draft')
    qtbot.waitUntil(lambda:bool(host.network.host.deferred))
    if disconnect:
        guest.network.client.socket.abort();qtbot.waitUntil(lambda:session.network_role=='disconnected')
    guest.config.values.update(autosave=True,autosave_minutes=1);session.last_autosave=0
    guest.tick();assert path.read_bytes()==original and session.controller.dirty
    host.io_busy=False


def test_leaving_room_restores_autosave_preference_with_fresh_interval(windows,qtbot,tmp_path,monkeypatch):
    host,join=windows
    target=tmp_path/'local.ofd';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    assert host.save();original=target.read_bytes();session=host.session
    ident=host.controller.data['text_blocks'][0]['id'];host.controller.update('text_blocks',ident,'content','Reviewed locally')
    host.config.values.update(autosave=True,autosave_minutes=1);session.last_autosave=0
    host.network.stop();host.tick()
    assert target.read_bytes()==original and session.last_autosave>0 and host.config.get('autosave') is True
    session.last_autosave=0;host.tick()
    assert read(target)[0]['text_blocks'][0]['content']=='Reviewed locally'


def member_row(dialog,ident):
    return next(dialog.members.topLevelItem(i) for i in range(dialog.members.topLevelItemCount())
                if dialog.members.topLevelItem(i).data(0,Qt.UserRole)==ident)


def test_host_changes_joined_member_access_from_visible_controls(windows,qtbot):
    host,join=windows;guest=join();host.network.show();d=host.network.dialog
    qtbot.wait(40)
    row=member_row(d,guest.network.ident)
    d.members.setCurrentItem(row)
    assert d.role_choice.isVisible() and d.role_apply.isVisible() and d.role_choice.isEnabled()
    assert d.role_choice.currentData()=='editor' and not d.role_apply.isEnabled()
    d.role_choice.setCurrentIndex(d.role_choice.findData('viewer'))
    assert d.role_apply.isEnabled()
    qtbot.mouseClick(d.role_apply,Qt.LeftButton)
    qtbot.waitUntil(lambda:guest.network.members[guest.network.ident]['role']=='viewer')
    assert not guest.network.editing() and member_row(d,guest.network.ident).text(1)=='只读成员'
    assert not d.role_apply.isEnabled()
    d.role_choice.setCurrentIndex(d.role_choice.findData('editor'));qtbot.mouseClick(d.role_apply,Qt.LeftButton)
    qtbot.waitUntil(lambda:guest.network.editing())
    assert member_row(d,guest.network.ident).text(1)=='编辑成员'
    ident=guest.controller.data['text_blocks'][0]['id'];acquire_ui(qtbot,guest,ident)
    guest.controller.update('text_blocks',ident,'content','Granted after joining')
    qtbot.waitUntil(lambda:host.controller.item('text_blocks',ident)['content']=='Granted after joining')
    d.close()


def test_readonly_mode_updates_effective_roles_without_changing_grants(windows,qtbot,monkeypatch):
    host,join=windows;guest=join();host.network.show();d=host.network.dialog
    assert not host.network.locks
    assert member_row(d,guest.network.ident).text(1)=='编辑成员'
    # Keep the actual popup visible while the mode changes, to check live labels.
    monkeypatch.setattr(host,'isActiveWindow',lambda:True)
    qtbot.keyPress(host,Qt.Key_F8)
    host.network.host.permissions(mode='view')
    qtbot.waitUntil(lambda:guest.network.mode=='view')
    assert host.network.members[guest.network.ident]['role']=='editor'
    assert host.network.effective_role(guest.network.ident)=='viewer' and not guest.network.editing()
    assert member_row(d,guest.network.ident).text(1)=='只读成员'
    assert '房间当前只读' in member_row(d,guest.network.ident).toolTip(1)
    peek_text='\n'.join(text.text() for _,_,text in host.network_peek.member_rows)
    assert 'Guest · 只读成员' in peek_text and 'Host · 房主' in peek_text
    host.network.host.permissions(mode='edit');qtbot.waitUntil(lambda:guest.network.mode=='edit')
    assert guest.network.editing() and member_row(d,guest.network.ident).text(1)=='编辑成员'
    qtbot.keyRelease(host,Qt.Key_F8);d.close()


def test_readonly_new_member_can_be_granted_access_after_collaboration_starts(windows,qtbot):
    host,join=windows;host.network.host.permissions(mode='view');guest=join()
    host.network.show();d=host.network.dialog;d.members.setCurrentItem(member_row(d,guest.network.ident))
    assert d.role_choice.currentData()=='viewer'
    host.network.host.permissions(mode='edit');qtbot.waitUntil(lambda:guest.network.mode=='edit')
    assert not guest.network.editing()  # A mode change never auto-promotes a viewer.
    d.role_choice.setCurrentIndex(d.role_choice.findData('editor'));qtbot.mouseClick(d.role_apply,Qt.LeftButton)
    qtbot.waitUntil(lambda:guest.network.editing())
    host.network.host.permissions(mode='view');qtbot.waitUntil(lambda:guest.network.mode=='view')
    d.role_choice.setCurrentIndex(d.role_choice.findData('viewer'));qtbot.mouseClick(d.role_apply,Qt.LeftButton)
    qtbot.waitUntil(lambda:guest.network.members[guest.network.ident]['role']=='viewer')
    host.network.host.permissions(mode='edit');qtbot.waitUntil(lambda:guest.network.mode=='edit')
    assert not guest.network.editing() and member_row(d,guest.network.ident).text(1)=='只读成员'
    d.close()


def test_presence_refresh_preserves_selected_member_and_unapplied_access_choice(windows,qtbot):
    host,join=windows;guest=join();host.network.show();d=host.network.dialog
    d.members.setCurrentItem(member_row(d,guest.network.ident))
    d.role_choice.setCurrentIndex(d.role_choice.findData('viewer'))
    card=host.controller.data['text_blocks'][0]['id']
    for position in [0,1,2]:
        host.network.received_presence(dict(id=guest.network.ident,group='text_blocks',card=card,cursor=position,anchor=0))
        assert d.selected()==guest.network.ident and d.role_choice.currentData()=='viewer' and d.role_apply.isEnabled()
    assert host.network.members[guest.network.ident]['role']=='editor'
    qtbot.mouseClick(d.role_apply,Qt.LeftButton)
    qtbot.waitUntil(lambda:guest.network.members[guest.network.ident]['role']=='viewer');d.close()


def test_only_host_controls_member_access_and_host_identity_is_protected(windows,qtbot):
    host,join=windows;guest=join();host.network.show();guest.network.show()
    d=host.network.dialog;d.members.setCurrentItem(member_row(d,host.network.ident))
    assert not d.role_choice.isEnabled() and not d.role_apply.isEnabled() and not d.kick_button.isEnabled()
    g=guest.network.dialog;g.members.setCurrentItem(member_row(g,guest.network.ident))
    assert not g.role_choice.isEnabled() and not g.role_apply.isEnabled() and not g.kick_button.isEnabled()
    assert '仅房主' in g.permission_hint.text()
    d.close();g.close()


def test_member_access_controls_retranslate_and_preserve_target(windows,qtbot):
    host,join=windows;guest=join();host.network.show();d=host.network.dialog
    d.members.setCurrentItem(member_row(d,guest.network.ident));host.network.host.permissions(mode='view')
    host.switch_language('en',persist=False)
    assert d.selected()==guest.network.ident and d.members.headerItem().text(1)=='Current access'
    assert member_row(d,guest.network.ident).text(1)=='Viewer'  # EN catalog's existing role name.
    assert d.role_apply.text()=='Apply access' and 'read-only room' in d.permission_hint.text()
    d.close()


def structural_add(data,name='Admin order'):
    result=deepcopy(data);ident=uid()
    result['orders'].append(dict(id=ident,name=name,expanded=True))
    return result,ident


def grant_admin(qtbot,host,client):
    host.permissions(member=client.ident,role='admin')
    qtbot.waitUntil(lambda:any(m['id']==client.ident and m['role']=='admin' for m in client.messages[-1]['members']))


def test_admin_structure_readonly_color_and_revoke(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);grant_admin(qtbot,host,client)
    host.permissions(mode='view');qtbot.waitUntil(lambda:client.messages[-1]['mode']=='view')
    before=deepcopy(host.data);after,ident=structural_add(before)
    client.change_structure(before,after);command=deepcopy(next(iter(client.pending.values())))
    qtbot.waitUntil(lambda:not client.pending)
    assert host.data['orders'][-1]['id']==ident and host.host_saved is False
    revision=host.revision;client.send(command);qtbot.wait(70);assert host.revision==revision
    first=host.data['text_blocks'][0]['id'];lock(qtbot,host,client,first)
    client.edit('text_blocks',first,'color',None,'#66BBEE');qtbot.waitUntil(lambda:not client.pending)
    assert host.data['text_blocks'][0]['color']=='#66BBEE'
    host.permissions(member=client.ident,role='editor');assert not host.locks
    before=deepcopy(host.data);after,_=structural_add(before,'forbidden')
    client.change_structure(before,after);qtbot.waitUntil(lambda:bool(client.rejected))
    assert host.data==before


@pytest.mark.parametrize('attack',['editor','viewer','field','locked-delete','locked-reparent','stale','metadata'])
def test_structure_server_boundary(room,qtbot,attack):
    host,join=room;client=join();other=join('Other');ready(qtbot,client);ready(qtbot,other)
    grant_admin(qtbot,host,client)
    before=deepcopy(host.data);after,ident=structural_add(before)
    if attack in ('editor','viewer'):host.permissions(member=client.ident,role=attack)
    elif attack=='field':after['text_blocks'][0]['content']='smuggled'
    elif attack in ('locked-delete','locked-reparent'):
        first=host.data['text_blocks'][0]['id'];lock(qtbot,host,other,first)
        if attack=='locked-delete':after['text_blocks']=[]
        else:after['text_blocks'][0]['order_id']=ident
    elif attack=='stale':
        changed=deepcopy(host.data);changed['text_blocks'][0]['content']='concurrent';host.publish(changed)
    elif attack=='metadata':after['metadata']['name']='not allowed to change host metadata'
    expected=deepcopy(host.data)
    client.change_structure(before,after)
    qtbot.waitUntil(lambda:not client.pending)
    if attack=='metadata':
        assert not client.rejected and host.data['metadata']==expected['metadata']
    else:assert client.rejected and host.data==expected


def test_editor_cannot_change_color_even_with_lock(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);ident=host.data['text_blocks'][0]['id'];lock(qtbot,host,client,ident)
    client.edit('text_blocks',ident,'color',None,'#66BBEE');qtbot.waitUntil(lambda:bool(client.rejected))
    assert 'color' not in host.data['text_blocks'][0]


def test_structure_queue_rechecks_revoked_admin(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);grant_admin(qtbot,host,client)
    busy=[True];host.accept_edits=lambda:not busy[0]
    before=deepcopy(host.data);after,_=structural_add(before)
    client.change_structure(before,after);qtbot.waitUntil(lambda:len(host.deferred)==1)
    host.permissions(member=client.ident,role='viewer');busy[0]=False
    qtbot.waitUntil(lambda:bool(client.rejected));assert host.data==before


def test_two_admins_stale_structure_never_overwrites(room,qtbot):
    host,join=room;a=join('A');b=join('B');ready(qtbot,a);ready(qtbot,b)
    grant_admin(qtbot,host,a);grant_admin(qtbot,host,b)
    before=deepcopy(host.data);one,first=structural_add(before,'one');two,second=structural_add(before,'two')
    a.change_structure(before,one);b.change_structure(before,two)
    qtbot.waitUntil(lambda:not a.pending and not b.pending)
    assert len(a.rejected)+len(b.rejected)==1
    assert len(host.data['orders'])==2
    assert sum(x['id'] in (first,second) for x in host.data['orders'])==1


def test_admin_ui_structure_color_undo_and_readonly(windows,qtbot,monkeypatch):
    host,join=windows;guest=join();net=guest.network
    host.network.host.permissions(member=net.ident,role='admin',mode='view')
    qtbot.waitUntil(lambda:net.effective_role(net.ident)=='admin')
    assert net.editing() and net.structuring() and net.guest()
    assert all(p.plus.isEnabled() for p in guest.panes.values())
    ident=guest.controller.add('orders',name='Admin created')
    qtbot.waitUntil(lambda:not net.client.pending)
    qtbot.waitUntil(lambda:host.controller.item('orders',ident) is not None)
    assert guest.controller.item('orders',ident) is not None
    guest.controller.undo();qtbot.waitUntil(lambda:not net.client.pending)
    assert host.controller.item('orders',ident) is None
    guest.controller.undo(True);qtbot.waitUntil(lambda:not net.client.pending)
    assert host.controller.item('orders',ident) is not None
    guest.set_card_color('orders',ident,'#66BBEE')
    qtbot.waitUntil(lambda:host.controller.item('orders',ident).get('color')=='#66BBEE')
    qtbot.waitUntil(lambda:not net.client.pending)
    assert not net.client.rejected
    host.network.host.permissions(member=net.ident,role='viewer')
    qtbot.waitUntil(lambda:net.effective_role(net.ident)=='viewer')
    assert not net.editing() and not net.structuring()
    guest.controller.delete('orders',ident)
    assert guest.controller.item('orders',ident) is not None


def test_admin_ui_role_choice_and_protected_owner(windows,qtbot):
    host,join=windows;guest=join();host.network.show();dialog=host.network.dialog
    row=member_row(dialog,guest.network.ident);dialog.members.setCurrentItem(row)
    dialog.role_choice.setCurrentIndex(dialog.role_choice.findData('admin'));dialog.role_apply.click()
    qtbot.waitUntil(lambda:guest.network.effective_role(guest.network.ident)=='admin')
    assert host.network.host.members[guest.network.ident]['role']=='admin'
    host.network.host.permissions(member=host.network.ident,role='admin')
    assert host.network.host.members[host.network.ident]['role']=='host'


def test_admin_add_button_and_cascade_delete(windows,qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    host,join=windows;guest=join();net=guest.network
    host.network.host.permissions(member=net.ident,role='admin')
    qtbot.waitUntil(lambda:net.structuring())
    count=len(host.controller.data['orders']);guest.panes['orders'].plus.click()
    qtbot.waitUntil(lambda:not net.client.pending and len(host.controller.data['orders'])==count+1)
    ident=guest.controller.selected
    # Avoid the delayed rename timer consuming the following add operation.
    qtbot.wait(60);guest.commit()
    child=guest.controller.add('text_blocks',ident)
    qtbot.waitUntil(lambda:not net.client.pending)
    assert host.controller.item('text_blocks',child)
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.Yes)
    guest.delete_card('orders',ident);qtbot.waitUntil(lambda:not net.client.pending)
    assert host.controller.item('orders',ident) is None and host.controller.item('text_blocks',child) is None


def test_admin_conflict_keeps_draft_and_private_tab(windows,qtbot):
    host,join=windows;guest=join(private=True);net=guest.network
    host.network.host.permissions(member=net.ident,role='admin')
    qtbot.waitUntil(lambda:net.structuring())
    private=guest.sessions[0];private_before=deepcopy(private.controller.data)
    host.controller.update('text_blocks',host.controller.data['text_blocks'][0]['id'],'content','Host new text')
    # Host's publish flush precedes applying the stale admin command.
    ident=guest.controller.add('orders',name='Keep this rejected draft')
    qtbot.waitUntil(lambda:bool(net.client.rejected))
    assert net.draft and any(x['id']==ident for x in net.draft['orders'])
    assert host.controller.item('orders',ident) is None
    assert private.controller.data==private_before
    assert not net.structuring() and not net.editing()


def test_admin_server_rejects_invalid_hierarchy(room,qtbot):
    host,join=room;client=join();ready(qtbot,client);grant_admin(qtbot,host,client)
    before=deepcopy(host.data);after=deepcopy(before)
    # Bypass client serialization validation, as an untrusted peer can.
    from app.network.room import document_text
    root=after['orders'][0]['id'];raw=document_text(after)
    raw=raw.replace('name = "Shared"','name = "Shared"\nparent_id = "'+root+'"')
    client.send(dict(type='structure',op='bad-cycle',expected=document_text(before),document=raw))
    rejected=[];client.failure.connect(rejected.append)
    qtbot.waitUntil(lambda:bool(rejected));assert host.data==before and client.ready


def add_shared_tables(w):
    from app.storage.structured import grid_text
    ids=[]
    def add():
        for i in range(2):
            ident=uid()
            ids.append(ident)
            w.controller.data['text_blocks'].append(
                dict(id=ident,order_id=w.controller.selected,name='Table '+str(i),expanded=True,
                     of_table=True,content=grid_text([['A','B'],['one','two']])))
    w.controller.transact('Tables',add)
    w.network.publish()
    return ids


def test_shared_table_exclusive_and_parallel_cells(windows,qtbot):
    host,join=windows
    a,b=add_shared_tables(host)
    guest=join()
    second=join('Second')
    key=('text_blocks',a)
    def grid(w,ident=a):return w.panes['text_blocks'].cards[ident].grid
    grid(guest).begin_cell(1,0)
    qtbot.waitUntil(lambda:grid(guest).cell_editor is not None)
    qtbot.waitUntil(lambda:second.network.locks.get(key)==guest.network.ident)
    assert host.network.locks[key]==guest.network.ident
    grid(host).begin_cell(1,1)
    grid(second).begin_cell(1,1)
    assert not grid(host).cell_editor and not grid(second).cell_editor
    grid(second,b).begin_cell(1,1)
    qtbot.waitUntil(lambda:grid(second,b).cell_editor is not None)
    grid(second,b).cell_editor[0].setPlainText('parallel')
    grid(second,b).finish_cell()
    qtbot.waitUntil(lambda:grid(host,b).item(1,1).text()=='parallel')
    assert grid(guest).cell_editor
    editor=grid(guest).cell_editor[0]
    editor.setPlainText('changed')
    qtbot.keyClick(editor,Qt.Key_Return)
    qtbot.waitUntil(lambda:key not in second.network.locks and grid(second).item(1,0).text()=='changed')
    assert grid(host).item(1,0).text()=='changed'
    assert not guest.network.client.rejected
    grid(host).begin_cell(1,0)
    assert grid(host).cell_editor
    grid(host).finish_cell(False)
    assert key not in host.network.locks


def test_shared_table_dialog_revoke_cancel_and_commit(windows,qtbot):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox
    from app.views.local_tools import edit_grid,Grid
    host,join=windows
    ident,_=add_shared_tables(host)
    g=join()
    key=('text_blocks',ident)
    def dialog():
        return next((d for d in g.findChildren(QDialog) if d.isVisible() and d.findChild(Grid)),None)
    def open_grid():
        edit_grid(g,ident)
        qtbot.waitUntil(lambda:dialog() is not None)
        d=dialog()
        d.findChild(Grid).item(1,1).setText('new')
        return d,d.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
    d,ok=open_grid()
    d.reject()
    qtbot.waitUntil(lambda:key not in host.network.locks)
    assert 'new' not in host.controller.item(*key)['content']
    d,ok=open_grid()
    host.network.host.permissions(mode='view')
    qtbot.waitUntil(lambda:not ok.isEnabled())
    assert key not in host.network.locks
    assert 'new' not in host.controller.item(*key)['content']
    d.reject()
    assert not g.panes['text_blocks'].cards[ident].edit_table.isEnabled()
    host.network.host.permissions(member=g.network.ident,role='admin')
    qtbot.waitUntil(lambda:g.network.structuring())
    d,ok=open_grid()
    ok.click()
    qtbot.waitUntil(lambda:'new' in host.controller.item(*key)['content'] and key not in host.network.locks)
    assert not g.network.client.rejected
    assert g.panes['text_blocks'].cards[ident].grid.item(1,1).text()=='new'


def test_shared_table_paste_waits_for_ack_and_undo_releases(windows,qtbot):
    from PySide6.QtWidgets import QApplication
    host,join=windows
    a,_=add_shared_tables(host)
    guest=join()
    key=('text_blocks',a)
    grid=guest.panes['text_blocks'].cards[a].grid
    grid.setCurrentCell(1,0)
    QApplication.clipboard().setText('a\tb\nc\td')
    host.io_busy=True
    try:
        grid.mutate('paste')
        qtbot.waitUntil(lambda:bool(host.network.host.deferred))
        assert host.network.locks[key]==guest.network.ident
    finally:
        host.io_busy=False
    qtbot.waitUntil(lambda:key not in host.network.locks)
    assert host.panes['text_blocks'].cards[a].grid.item(2,1).text()=='d'
    guest.controller.undo()
    qtbot.waitUntil(lambda:'one' in host.controller.item(*key)['content'] and key not in host.network.locks)
    assert not guest.network.client.rejected


def test_shared_table_disconnect_releases_and_invalid_content_rejected(windows,qtbot):
    host,join=windows
    ident,_=add_shared_tables(host)
    guest=join()
    key=('text_blocks',ident)
    acquire_ui(qtbot,guest,ident)
    original=host.controller.item(*key)['content']
    guest.network.client.edit(*key,'content',original,'invalid table')
    qtbot.waitUntil(lambda:bool(guest.network.client.rejected))
    assert host.controller.item(*key)['content']==original
    guest.network.stop()
    qtbot.waitUntil(lambda:key not in host.network.locks)


def test_shared_table_role_loss_preserves_inline_draft(windows,qtbot):
    from PySide6.QtWidgets import QDialog,QPlainTextEdit
    host,join=windows
    ident,_=add_shared_tables(host)
    g=join()
    grid=g.panes['text_blocks'].cards[ident].grid
    grid.begin_cell(1,0)
    qtbot.waitUntil(lambda:grid.cell_editor is not None)
    grid.cell_editor[0].setPlainText('keep my unsent text')
    host.network.host.permissions(member=g.network.ident,role='viewer')
    qtbot.waitUntil(lambda:grid.cell_editor is None)
    draft=next(d for d in g.findChildren(QDialog) if d.windowTitle()=='单元格修改未同步')
    assert draft.findChild(QPlainTextEdit).toPlainText()=='keep my unsent text'
    assert grid.item(1,0).text()=='one'
    assert ('text_blocks',ident) not in host.network.locks
    draft.close()


def test_shared_table_creation_and_readonly_copy(windows,qtbot):
    from PySide6.QtWidgets import QApplication,QDialog,QDialogButtonBox
    from app.views.local_tools import Grid,edit_grid
    host,join=windows
    guest=join()
    pane=guest.panes['text_blocks']
    assert not pane.add_table.isEnabled()
    host.network.host.permissions(member=guest.network.ident,role='admin',mode='view')
    qtbot.waitUntil(pane.add_table.isEnabled)
    edit_grid(guest)
    dlg=next(d for d in guest.findChildren(QDialog) if d.isVisible() and d.findChild(Grid))
    dlg.findChild(Grid).item(1,0).setText('shared')
    dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()
    qtbot.waitUntil(lambda:len(host.controller.data['text_blocks'])==3 and not guest.network.client.pending)
    table=host.controller.data['text_blocks'][-1]
    assert table['of_table'] and 'shared' in table['content']
    host.network.host.permissions(member=guest.network.ident,role='viewer')
    qtbot.waitUntil(lambda:not guest.network.editing())
    g=pane.cards[table['id']].grid
    g.setCurrentCell(1,0)
    g.copy()
    assert QApplication.clipboard().text()=='shared'
    g.mutate('clear')
    assert g.item(1,0).text()=='shared'
    assert not host.network.locks


def test_clipboard_room_permissions_and_locked_descendants(windows,qtbot):
    from app.models.document import DocumentError
    host,join=windows
    guest=join()
    root=host.controller.data['orders'][0]['id']
    guest.clips.choose('orders',root)
    guest.clips.copy()
    with pytest.raises(DocumentError):guest.clips.paste()
    acquire_ui(qtbot,guest,host.controller.data['text_blocks'][0]['id'])
    host.clips.choose('orders',root)
    with pytest.raises(DocumentError):host.clips.copy('cut')
    host.network.host.permissions(mode='view',allow_export=False)
    qtbot.waitUntil(lambda:not guest.session.network_allow_export)
    with pytest.raises(DocumentError):guest.clips.copy()
    host.network.host.permissions(member=guest.network.ident,role='admin',allow_export=True)
    qtbot.waitUntil(lambda:guest.network.structuring() and guest.session.network_allow_export)
    assert guest.clips.paste()
    qtbot.waitUntil(lambda:len(host.controller.data['orders'])==2 and not guest.network.client.pending)
    assert len(host.controller.data['text_blocks'])==4
