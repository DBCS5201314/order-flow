"""Connect one shared tab to a room; other document sessions stay private."""
from copy import deepcopy
from pathlib import Path
import time
from PySide6.QtCore import QObject,Signal,QTimer,Qt,QSignalBlocker
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication,QFileDialog
from app.commands.history import History,MISSING
from app.models.document import clone,validate
from app.network.room import RoomHost,RoomClient,GROUPS
from app.services.file_locations import suggested_output
from app.services.i18n import tr
from app.services.tutorials import bundled_tutorial_language
from app.storage.toml_store import Store


def field_value(item,field):
    return item.get(field) if item else None


def assign(item,field,value):
    if value is None:item.pop(field,None)
    else:item[field]=value


def content(data):
    return {g:[{k:v for k,v in x.items() if k not in ('expanded','editor_height')} for x in data[g]] for g in GROUPS}


class NetworkCoordinator(QObject):
    changed=Signal()

    def __init__(self,window):
        super().__init__(window)
        self.w=window;self.host=None;self.client=None;self.session=None;self.dialog=None
        self.members={};self.locks={};self.presences={};self.mode='view';self.allow_export=False
        self.actions={};self.applying=False;self.draft=None;self.last_invite='';self.last_name=''
        self.show_positions=True;self.last_error=''
        self.table_edits=set()
        self.table_releases=set()
        self.edit_draft=None
        self.unread=set();self.chat_messages=[];self.chat_unread=0;self.host_saved=None
        self.publish_timer=QTimer(self);self.publish_timer.setSingleShot(True);self.publish_timer.setInterval(100)
        self.publish_timer.timeout.connect(self.publish)
        self.position_timer=QTimer(self);self.position_timer.setSingleShot(True);self.position_timer.setInterval(100)
        self.position_timer.timeout.connect(self._send_position);self.position=None

    @property
    def ident(self):return self.host.host_id if self.host else self.client.ident if self.client else None

    def bound(self,session=None):return (session or self.w.session).network_role is not None

    def guest(self,session=None):return (session or self.w.session).network_role in ('client','disconnected')

    def can_export(self,session=None):
        session=session or self.w.session
        return not self.guest(session) or session.network_allow_export or bool(getattr(session,'network_draft',None)) or (session is self.session and self.has_draft())

    def has_draft(self):
        return bool(self.client and (self.client.pending or self.client.rejected)) or self.draft is not None

    def editing(self,session=None):
        session=session or self.w.session
        if session.network_role is None:return True
        if session is not self.session:return False
        return bool(self.host or (self.client and self.client.ready and not self.client.rejected and self.draft is None
            and not any(x.get('type')=='structure' for x in self.client.pending.values())
            and (self.members.get(self.ident,{}).get('role')=='admin' or
                 self.mode=='edit' and self.members.get(self.ident,{}).get('role')=='editor')))

    def structuring(self,session=None):
        session=session or self.w.session
        return not self.bound(session) or (session is self.session and bool(self.host or
            self.editing(session) and self.members.get(self.ident,{}).get('role')=='admin'
            and not self.client.pending))

    def effective_role(self,ident):
        role=self.members.get(ident,{}).get('role','viewer')
        if role in ('host','admin'):return role
        return 'editor' if self.mode=='edit' and role=='editor' else 'viewer'

    def member_role_hint(self,ident):
        role=self.members.get(ident,{}).get('role')
        if role=='admin':return tr('管理员可调整结构和颜色；只读分享时仍可编辑，同样遵守卡片锁。')
        if role=='host':return tr('房主始终可编辑，正式项目由房主保存。')
        if role=='editor' and self.mode!='edit':
            return tr('已授予编辑权限，但房间当前只读；重新开启协作后生效。')
        if role=='editor':return tr('可申请卡片编辑锁；同一卡片仍只允许一人编辑。')
        return tr('该成员为只读，开启协作后也需房主重新授权才能编辑。')

    def notice(self,message):
        self.w.statusBar().showMessage(tr(message),7000)

    def show(self):
        from app.views.network import NetworkDialog
        if self.dialog is not None:
            self.dialog.raise_();self.dialog.activateWindow();return
        self.w.commit();self.dialog=NetworkDialog(self.w)
        self.dialog.finished.connect(lambda _:setattr(self,'dialog',None))
        self.dialog.show()

    def _attach(self,session,role):
        self.session=session;session.network_role=role;session.keep_empty=True
        controller=session.controller;controller.history=History()
        controller.edit_policy=lambda action,g,i,f:self.policy(session,action,g,i,f)
        controller.transition_policy=self.transition
        controller.after_field=self.field_changed
        controller.after_structure=self.structure_changed
        controller.undo_handler=self.undo
        if role=='client':
            client=self.client
            controller.dirty_handler=lambda:bool(client.pending or client.rejected)

    def host_room(self,session,name,password,mode='view',allow_export=False,port=37631,material=None):
        if self.host or self.client:raise ValueError('请先退出当前房间。')
        self.last_error=''
        host=RoomHost(session.controller.data,name,password,mode,allow_export,self)
        try:host.listen(port,material=material)
        except Exception:host.stop();host.deleteLater();raise
        self.unread.clear();self.chat_messages.clear();self.chat_unread=0
        host.host_saved=bool(session.store.path and not session.controller.dirty)
        host.chat.connect(self.received_chat)
        self.host=host;self.mode=mode;self.allow_export=allow_export;self._attach(session,'host')
        host.flush=self.publish
        host.accept_edits=lambda:not self.w.io_busy and not getattr(self.w,'closing_documents',False)
        host.structure.connect(lambda data:self.apply_data(data,guest=False));host.changed.connect(self._host_state);host.patch.connect(self._host_patch);host.presence.connect(self.received_presence)
        self.source_callback=lambda kind:self.publish_timer.start() if not self.applying and kind not in ('selection','network') and not kind.startswith('expand:') else None
        session.controller.changed.connect(self.source_callback)
        self._host_state()
        # Lock an editor already focused when the room was created.
        self.w.commit();self.refresh_cards()
        return host

    def join_room(self,invite,name,password):
        if self.host or self.client:raise ValueError('请先退出当前房间。')
        self.last_error=''
        client=RoomClient(self);self.client=client;self.session=None;self.draft=None
        self.unread.clear();self.chat_messages.clear();self.chat_unread=0;self.host_saved=None
        client.chat.connect(lambda msg:self.received_chat(msg) if self.client is client else None)
        self.last_invite=invite;self.last_name=name
        client.state.connect(lambda msg:self.client_state(msg) if self.client is client else None)
        client.lock_result.connect(lambda g,i,ok:self.lock_result(g,i,ok) if self.client is client else None)
        client.presence.connect(lambda msg:self.received_presence(msg) if self.client is client else None)
        client.failure.connect(lambda message:self.failure(message) if self.client is client else None)
        client.disconnected.connect(lambda:self.disconnected(client))
        client.changed.connect(lambda:self.refresh() if self.client is client else None)
        try:client.join(invite,name,password)
        except Exception:
            self.client=None;client.stop();client.deleteLater();raise
        self.refresh()

    def _host_state(self):
        if not self.host:return
        self.host_saved=self.host.host_saved
        self.members=deepcopy(self.host.members);self.locks=dict(self.host.locks)
        self.mode=self.host.mode;self.allow_export=self.host.allow_export
        self.presences={k:v for k,v in self.presences.items() if k in self.members}
        self.refresh()

    def publish(self):
        self.publish_timer.stop()
        if self.host and self.session and not self.applying:
            try:self.host.publish(self.session.controller.data)
            except Exception:
                self.stop(flush=False)
                self.notice('共享数据无法继续同步，房间已结束；本地修改已保留。')

    def policy(self,session,action,group,ident,field):
        if self.applying or (action=='field' and field=='editor_height'):return True
        if session is not self.session:
            self.notice('此标签已断线，只能查看或另存副本。');return False
        if action=='structure':
            if self.structuring(session):return True
            self.notice('结构调整需要房主或管理员权限，并等待当前修改同步完成。');return False
        if not self.editing(session):
            self.notice('当前没有编辑权限或连接已中断。');return False
        if field=='color' and not self.structuring(session):return False
        owner=self.locks.get((group,ident))
        if owner==self.ident:return True
        if self.host and owner is None:
            self.publish()
            return self.host.lock(self.ident,group,ident) if self.host else True
        self.notice('请先取得此卡片的编辑权。');return False

    def transition(self,before,after):
        if self.host or self.client:
            remaining={(g,x['id']):x for g in GROUPS for x in after[g]}
            previous={(g,x['id']):x for g in GROUPS for x in before[g]}
            if any(owner!=self.ident and (key not in remaining or
                    any(previous.get(key,{}).get(f)!=remaining[key].get(f) for f in ('parent_id','order_id')))
                    for key,owner in self.locks.items()):
                self.notice('有成员正在编辑相关卡片，请先结束其编辑再删除。');return False
        return True

    def structure_changed(self,before,after):
        if self.applying or not self.client:return
        self.edit_draft=clone(after)
        try:self.client.change_structure(before,after)
        except Exception:
            self.draft=clone(after)
            self.failure('连接已中断，未发送修改。')

    def field_changed(self,group,ident,field,before,after):
        if self.applying or field=='editor_height':return
        if self.client and self.session:
            self.edit_draft=clone(self.session.controller.data)
            try:self.client.edit(group,ident,field,None if before is MISSING else before,None if after is MISSING else after)
            except Exception:self.failure('连接已中断，未发送修改。')

    def acquire(self,card,rename=False):
        if not self.bound(card.session):return True
        if card.session is not self.session or not self.editing(card.session):return False
        key=(card.group,card.ident);owner=self.locks.get(key)
        if owner==self.ident:return True
        if owner is not None:
            self.notice(tr('此卡片正在由 {v0} 编辑。',v0=self.members.get(owner,{}).get('name','')));return False
        if self.host:
            self.publish()
            return self.host.lock(self.ident,*key) if self.host else True
        def activate():
            if self.w.session is not self.session:return
            current=self.w.panes[key[0]].cards.get(key[1])
            if current is None:return
            if rename:current.rename()
            elif current.editor:
                current.editor.setReadOnly(False);current.editor.setFocus()
        self.request_lock(key,activate)
        return False

    def request_lock(self,key,callback):
        if self.locks.get(key)==self.ident:callback();return
        if self.host:
            self.publish()
            if self.host and self.host.lock(self.ident,*key):callback()
            return
        if not self.client or not self.client.ready:return
        if key not in self.actions:
            self.actions[key]=[];self.client.send(dict(type='lock',group=key[0],card=key[1]))
        self.actions[key].append(callback)

    def lock_result(self,group,ident,ok):
        actions=self.actions.pop((group,ident),[])
        if ok:
            for action in actions:action()
        else:self.notice('未能取得编辑权，卡片可能已被其他成员占用。')
        self.refresh_cards()

    def finish_table(self,session,ident):
        if session is not self.session:return
        key=('text_blocks',ident)
        if key not in self.table_edits:return
        self.table_edits.discard(key)
        self.table_releases.add(key)
        self.flush_table_releases()

    def flush_table_releases(self):
        # A busy host may defer a patch while saving. Keep the lease until ack.
        for key in tuple(self.table_releases):
            if self.client and any((p.get('group'),p.get('card'))==key for p in self.client.pending.values()):
                continue
            self.table_releases.discard(key)
            self.release(*key)
            if self.client and self.locks.get(key)==self.ident:
                self.locks.pop(key,None)

    def release_later(self,session,group,ident):
        def release():
            if session is not self.session:return
            card=self.w.panes[group].cards.get(ident) if self.w.session is session else None
            focus=QApplication.focusWidget()
            if card is not None and focus is not None and card.isAncestorOf(focus):return
            self.release(group,ident)
        QTimer.singleShot(0,release)

    def release(self,group,ident):
        if (group,ident) in self.table_edits or (group,ident) in self.table_releases:return
        if self.locks.get((group,ident))!=self.ident:return
        if self.host:self.host.unlock(self.ident,group,ident)
        elif self.client and self.client.ready:self.client.send(dict(type='unlock',group=group,card=ident))

    def _host_patch(self,group,ident,field,value):
        if not self.session:return
        data=clone(self.session.controller.data)
        item=next(x for x in data[group] if x['id']==ident);assign(item,field,value)
        self.unread.add((group,ident))
        self.apply_data(data,guest=False)

    def client_state(self,message):
        initial=self.session is None
        self.host_saved=message.get('host_saved')
        if self.session is None:
            self.w.prepare_tab();self._attach(self.w.session,'client')
            self.session.document_label=message['data']['metadata']['name']+'.ofd'
        elif self.w.session is self.session:
            next_locks={(x['group'],x['card']):x['owner'] for x in message['locks']}
            next_role=next((x['role'] for x in message['members'] if x['id']==self.ident),'viewer')
            for group,pane in self.w.panes.items():
                for ident,card in pane.cards.items():
                    item=self.session.controller.item(group,ident)
                    if (card.name_edit.isVisible() and card.name_edit.text().strip() and card.name_edit.text()!=item['name']
                            and (not (next_role=='admin' or message['mode']=='edit' and next_role=='editor') or next_locks.get((group,ident))!=self.ident)):
                        if self.draft is None:self.draft=clone(self.session.controller.data)
                        target=next((x for x in self.draft[group] if x['id']==ident),None)
                        if target:target['name']=card.name_edit.text()
                        self.client.rejected.append(dict(group=group,card=ident,field='name',value=card.name_edit.text()))
                        self.w.safe(lambda:self.w.safety.write_recovery(self.draft,self.session.store,self.session.recovery_key))
                        self.failure('编辑权限改变，未提交的名称已保留为草稿。')
        self.members={x['id']:x for x in message['members']}
        self.locks={(x['group'],x['card']):x['owner'] for x in message['locks']}
        self.mode=message['mode'];self.allow_export=message['allow_export']
        self.session.network_allow_export=self.allow_export
        self.presences={k:v for k,v in self.presences.items() if k in self.members}
        data=clone(message['data']);baseline=clone(data)
        if not initial:
            old=self.session.controller.data
            for group in GROUPS:
                previous={x['id']:x for x in old[group]}
                for item in data[group]:
                    before=previous.get(item['id'])
                    if before is None or any(before.get(f)!=item.get(f) for f in ('name','content','color')):
                        # Own pending/acknowledged edits are already displayed.
                        own=any(cmd.get('type')=='structure' or cmd.get('group')==group and cmd.get('card')==item['id'] for cmd in self.client.pending.values())
                        if not own:self.unread.add((group,item['id']))
            existing={(g,x['id']) for g in GROUPS for x in data[g]}
            self.unread.intersection_update(existing)
        # Keep later unacknowledged local keystrokes visible over an older ack.
        for command in self.client.pending.values():
            if command.get('type')=='structure':
                from app.storage.toml_store import parse
                pending,_=parse(command['document'])
                for group in GROUPS:data[group]=clone(pending[group])
                continue
            item=next((x for x in data[command['group']] if x['id']==command['card']),None)
            if item:assign(item,command['field'],command['value'])
        self.apply_data(data,guest=True,baseline=baseline)
        self.flush_table_releases()
        if not self.client.pending and not self.client.rejected:self.edit_draft=None
        self.refresh()

    def apply_data(self,data,guest=False,baseline=None):
        session=self.session;c=session.controller;old=c.data
        # Expand/collapse and editor height belong to each member's own view.
        for group in GROUPS:
            previous={x['id']:x for x in old[group]}
            for item in data[group]:
                if item['id'] in previous:
                    for field in ('expanded','editor_height'):
                        if field in previous[item['id']]:item[field]=previous[item['id']][field]
                        else:item.pop(field,None)
        c.data=data
        if guest:c.saved=clone(baseline or data)
        if c.selected not in {x['id'] for x in data['orders']}:
            c.selected=data['orders'][0]['id'] if data['orders'] else None
        if self.w.session is not session:self.w.update_tabs();return
        structure=lambda d:{g:[(x['id'],x.get('parent_id'),x.get('order_id')) for x in d[g]] for g in GROUPS}
        if structure(old)!=structure(data):
            focused=None
            for group,pane in self.w.panes.items():
                for ident,card in pane.cards.items():
                    if card.editor is QApplication.focusWidget():focused=(group,ident,None)
                    elif card.name_edit.isVisible() and card.name_edit is QApplication.focusWidget():
                        focused=(group,ident,(card.name_edit.text(),card.name_edit.cursorPosition()))
            self.w.render()
            if focused:
                group,ident,name_state=focused;card=self.w.panes[group].cards.get(ident)
                if card:
                    if name_state:
                        card.rename();card.name_edit.setText(name_state[0]);card.name_edit.setCursorPosition(name_state[1])
                    elif card.editor:card.editor.setFocus()
        else:
            for group in GROUPS:
                previous={x['id']:x for x in old[group]}
                for item in data[group]:
                    card=self.w.panes[group].cards.get(item['id'])
                    if card is None:continue
                    if item.get('color')!=previous[item['id']].get('color'):
                        self.w.capture_editors();self.w.panes[group].replace_card(item['id']);continue
                    card.label.full=item['name'];card.label.setToolTip(item['name'])
                    card.label.setText(card.label.fontMetrics().elidedText(item['name'],Qt.ElideRight,card.label.width()))
                    if hasattr(card,'grid') and previous[item['id']]['content']!=item['content']:
                        from app.storage.structured import grid_rows
                        card.grid.interrupted()
                        card.grid.set_rows(grid_rows(item['content']))
                    if card.editor and card.editor.toPlainText()!=item['content']:
                        cursor=card.editor.textCursor();position=cursor.position();anchor=cursor.anchor();scroll=card.editor.verticalScrollBar().value()
                        with QSignalBlocker(card.editor):card.editor.setPlainText(item['content'])
                        limit=card.editor.document().characterCount()-1;cursor=card.editor.textCursor()
                        cursor.setPosition(min(anchor,limit));cursor.setPosition(min(position,limit),QTextCursor.KeepAnchor)
                        card.editor.setTextCursor(cursor);card.editor.verticalScrollBar().setValue(scroll);card.schedule_height()
            self.w.update_info()
        self.refresh_cards()
        self.changed.emit()

    def failure(self,message):
        self.last_error=message
        if self.client and self.client.rejected and self.session and self.draft is None:
            self.draft=clone(self.edit_draft or self.session.controller.data)
            self.w.safe(lambda:self.w.safety.write_recovery(self.draft,self.session.store,self.session.recovery_key))
        self.notice(message);self.refresh_cards();self.changed.emit()

    def disconnected(self,client):
        if self.client is not client:return
        if self.session:
            self.session.network_role='disconnected'
            if self.has_draft():
                self.draft=clone(self.draft or self.edit_draft or self.session.controller.data)
                self.w.safe(lambda:self.w.safety.write_recovery(self.draft,self.session.store,self.session.recovery_key))
        self.table_edits.clear();self.table_releases.clear()
        self.actions.clear();self.notice('连接已中断，已保留当前内容和未同步修改。重新加入会打开新标签。');self.refresh()

    def stop(self,flush=True):
        session=self.session
        self.publish_timer.stop();self.position_timer.stop()
        if self.host:
            if flush:
                self.publish()
                if self.host is None:return
            self.host.stop();self.host.deleteLater()
            if session:
                session.controller.changed.disconnect(self.source_callback)
                session.network_role=None;session.last_autosave=time.monotonic();session.controller.history=History()
                c=session.controller;c.edit_policy=c.transition_policy=c.after_field=c.after_structure=c.undo_handler=c.dirty_handler=None
            self.host=None
        if self.client:
            client=self.client
            # Preserve a disconnected tab and its drafts instead of replacing it.
            if session:
                session.network_role='disconnected'
                session.controller.edit_policy=lambda a,g,i,f:f=='editor_height'
                session.controller.after_field=None;session.controller.after_structure=None;session.controller.transition_policy=None
                session.controller.undo_handler=lambda redo:self.notice('断线副本请先另存为本地项目。')
                session.network_draft=clone(self.draft or session.controller.data) if self.has_draft() else None
            self.client=None;client.stop();client.deleteLater()
        self.unread.clear();self.chat_messages.clear();self.chat_unread=0;self.host_saved=None
        self.table_edits.clear();self.table_releases.clear()
        self.session=None;self.members={};self.locks={};self.presences={};self.actions={};self.draft=None;self.edit_draft=None
        self.refresh()

    def close_session(self,session):
        if session is self.session:self.stop()

    def save_copy(self):
        session=self.w.session
        if not self.can_export(session):
            self.notice('房主未允许下载或导出副本。');return False
        suggested=suggested_output(session.controller.data['metadata']['name']+'-copy.ofd')
        path,_=QFileDialog.getSaveFileName(self.w,tr('保存联机副本'),str(suggested),'Order Flow (*.ofd)',options=QFileDialog.DontUseNativeDialog)
        if not path:return False
        target=Path(path)
        if not target.suffix:target=target.with_suffix('.ofd')
        if target.suffix.lower()!='.ofd':self.notice('项目文件请使用 .ofd 扩展名；TOML 配置请通过导出保存。');return False
        if bundled_tutorial_language(target) or any(s.store.path and s.store.path.resolve()==target.resolve() for s in self.w.sessions):
            self.notice('不能覆盖已打开的源文档或内置教程，请选择其他路径。');return False
        data=(self.draft if session is self.session and self.draft else getattr(session,'network_draft',None)) or session.controller.data
        self.w.perform_io(tr('正在保存联机副本…'),lambda:Store().save(data,target,save_as=True))
        self.w.safe(lambda:self.w.config.recent(target))
        self.notice('副本已保存；共享项目和连接保持不变。');return True

    def export_snapshot(self):
        session=self.w.session
        draft=self.draft if session is self.session else getattr(session,'network_draft',None)
        return clone(draft or session.controller.data)

    def undo(self,redo=False):
        if not self.session or not self.editing():self.notice('当前没有编辑权限或连接已中断。');return
        c=self.session.controller;history=c.history
        if self.client and self.client.pending:self.notice('请等待当前修改同步完成。');return
        index=history.index if redo else history.index-1
        if not 0<=index<len(history.entries):return
        entry=history.entries[index];expected=entry['before' if redo else 'after'];desired=entry['after' if redo else 'before']
        if entry['kind']=='state':
            if not self.structuring() or content(c.data)!=content(expected):self.notice('内容已被其他成员修改，不能撤销覆盖其工作。');return
            candidate=clone(desired);candidate['metadata']=clone(c.data['metadata'])
            if not self.transition(c.data,candidate):return
            before=clone(c.data);c.data=candidate
            self.structure_changed(before,candidate)
        else:
            group=entry['group'];ident=entry['id'];field=entry['field'];item=c.item(group,ident)
            if field=='color' and not self.structuring():return
            if item is None or field_value(item,field)!=(None if expected is MISSING else expected):
                self.notice('内容已被其他成员修改，不能撤销覆盖其工作。');return
            if field!='editor_height' and self.locks.get((group,ident))!=self.ident:
                self.request_lock((group,ident),lambda:self.undo(redo));return
            before=field_value(item,field);after=None if desired is MISSING else desired
            assign(item,field,after)
            if self.client and field!='editor_height':
                self.edit_draft=clone(c.data)
                self.client.edit(group,ident,field,before,after)
        history.index+=1 if redo else -1;history.barrier();c.changed.emit('structure')
        if self.host:self.publish()
        if entry['kind']=='field' and item.get('of_table') and field!='editor_height':
            self.table_releases.add((group,ident))
            self.flush_table_releases()

    def position_changed(self,card):
        if card.session is not self.session or card.editor is None or not card.editor.hasFocus():return
        cursor=card.editor.textCursor()
        self.position=dict(type='presence',group=card.group,card=card.ident,cursor=cursor.position(),anchor=cursor.anchor())
        self.position_timer.start()

    def mouse_position(self,card,point):
        if card.session is self.session and card.editor is not None:
            cursor=card.editor.textCursor()
            self.position=dict(type='presence',group=card.group,card=card.ident,cursor=cursor.position(),anchor=cursor.anchor())
            self.position['mouse']=card.editor.cursorForPosition(point).position()
            self.position_timer.start()

    def _send_position(self):
        if not self.position:return
        if self.host:self.host.send_presence(self.ident,self.position)
        elif self.client and self.client.ready:self.client.send(self.position)

    def order_position(self,ident):
        if self.session is not self.w.session or ident is None:return
        self.position=dict(type='presence',group='orders',card=ident,cursor=0,anchor=0)
        self.position_timer.start()

    def received_presence(self,message):
        if message.get('id') not in self.members:return
        self.presences[message['id']]=message
        self.changed.emit()
        if self.session is self.w.session:
            self.refresh_cards()

    def jump(self,ident):
        position=self.presences.get(ident) or next((dict(group=group,card=card) for (group,card),owner in self.locks.items() if owner==ident),None)
        if position:self.navigate(position['group'],position['card'])

    def navigate(self,group,card_id):
        if self.session not in self.w.sessions:return
        self.w.tabs.setCurrentIndex(self.w.sessions.index(self.session))
        c=self.session.controller
        item=c.item(group,card_id)
        if item is None:return
        order_id=card_id if group=='orders' else item.get('order_id')
        if order_id:
            parent=c.item('orders',order_id)
            while parent and parent.get('parent_id'):
                parent=c.item('orders',parent['parent_id']);parent['expanded']=True
            c.selected=order_id
        self.w.render()
        pane=self.w.panes[group]
        card=pane.ensure_order(card_id) if group=='orders' else pane.cards.get(card_id)
        if card:
            if group!='orders':self.w.panes[group].scroll.ensureWidgetVisible(card)
            elif card_id in self.w.panes['orders'].nodes:self.w.panes['orders'].tree.scrollToItem(self.w.panes['orders'].nodes[card_id])
            self.mark_read(group,card_id)

    def mark_read(self,group,ident):
        if self.w.session is self.session and (group,ident) in self.unread:
            self.unread.discard((group,ident));self.refresh_cards();self.changed.emit()

    def next_unread(self):
        if self.session not in self.w.sessions:return
        for group in GROUPS:
            for item in self.session.controller.data[group]:
                if (group,item['id']) in self.unread:
                    self.navigate(group,item['id'])
                    return

    def received_chat(self,message):
        self.chat_messages.append(dict(message));self.chat_messages=self.chat_messages[-200:]
        viewing=bool(self.dialog and self.dialog.isVisible() and self.dialog.isActiveWindow() and self.dialog.tabs.currentIndex()==3)
        if message['sender']!=self.ident and not viewing:self.chat_unread=min(200,self.chat_unread+1)
        self.changed.emit()

    def send_chat(self,text):
        from app.network.room import chat_text
        text=chat_text(text)
        self.last_error=''
        if self.host:self.host.send_chat(self.ident,text)
        elif self.client and self.client.ready:
            if not self.client.send(dict(type='chat',text=text)):raise ValueError('聊天消息未发送，请检查长度或稍后再试。')
        else:raise ValueError('当前未连接房间。')

    def save_completed(self,session):
        if self.host and session is self.session:
            self.publish()
            if self.host:self.host.saved()

    def status_lines(self):
        if self.client and not self.client.ready:
            connection=tr('连接已中断；重新加入会打开新标签。') if self.session else tr('正在连接房间…')
        elif self.host or (self.client and self.client.ready):connection=tr('已连接 · {v0} 人',v0=len(self.members))
        else:connection=tr('尚未连接，单击以创建或加入房间。')
        if self.draft is not None or (self.client and self.client.rejected):sync=tr('有未同步或被拒绝的修改，请先保存草稿副本。')
        elif self.client and self.client.pending:sync=tr('有 {v0} 项修改待同步。',v0=len(self.client.pending))
        elif self.client and not self.client.ready:sync=tr('连接恢复前无法发送修改。')
        elif self.publish_timer.isActive():sync=tr('正在发送修改…')
        else:sync=tr('修改已同步') if self.host or self.client else ''
        saved=(tr('房主已保存到磁盘') if self.host_saved is True else
               tr('房主有尚未保存的修改') if self.host_saved is False else tr('尚未确认房主保存状态'))
        if self.host and self.session:
            saved=tr('房主有尚未保存的修改') if self.session.controller.dirty or not self.session.store.path else tr('房主已保存到磁盘')
        if self.client and not self.client.ready:saved=tr('已断线，无法确认房主当前保存状态。')
        return connection,sync,saved if self.host or self.client else ''

    def refresh_cards(self):
        if not hasattr(self.w,'panes'):return
        for pane in self.w.panes.values():
            for card in pane.cards.values():self.configure_card(card)
        for pane in self.w.panes.values():pane.update_actions()

    def configure_card(self,card):
        bound=self.bound(card.session);current=card.session is self.session
        owner=self.locks.get((card.group,card.ident)) if current else None
        editable=not bound or (self.editing(card.session) and owner==self.ident)
        if bound:
            structure=self.structuring(card.session)
            card.plus.setEnabled(structure);card.handle.setEnabled(structure)
            if card.editor:card.editor.setReadOnly(not editable)
            card.name_edit.setReadOnly(not editable)
        else:
            card.plus.setEnabled(True);card.handle.setEnabled(True)
            if card.editor:card.editor.setReadOnly(False)
            card.name_edit.setReadOnly(False)
        if hasattr(card,'grid'):
            can_edit=not bound or (self.editing(card.session) and owner in (None,self.ident))
            card.edit_table.setEnabled(can_edit)
            other=self.members.get(owner) if current and owner and owner!=self.ident else None
            card.edit_table.setText(tr('编辑中') if other else tr('放大编辑'))
            card.edit_table.setToolTip(tr('此卡片正在由 {v0} 编辑。',v0=other['name']) if other else '')
            if bound and card.grid.cell_editor and not editable:
                card.grid.interrupted()
        if hasattr(card,'unread_label'):
            card.unread_label.setVisible(current and (card.group,card.ident) in self.unread)
            card.unread_label.setToolTip(tr('有其他成员的未读修改'))
        if hasattr(card,'presence_label'):
            member=self.members.get(owner)
            card.presence_label.setText(member['name'] if member else '')
            card.presence_label.setToolTip(tr('正在编辑：{v0}',v0=member['name']) if member else '')
            if member:card.presence_label.setStyleSheet('font-size:9pt;color:'+member['color']+';')
            card.presence_label.setVisible(bool(member))
        if card.editor:
            from PySide6.QtWidgets import QTextEdit
            from PySide6.QtGui import QTextCursor,QColor
            selections=[]
            if current and self.show_positions:
                for ident,position in self.presences.items():
                    if ident==self.ident or position.get('group')!=card.group or position.get('card')!=card.ident:continue
                    member=self.members.get(ident)
                    if not member:continue
                    cursor=QTextCursor(card.editor.document());limit=card.editor.document().characterCount()-1
                    cursor.setPosition(max(0,min(position.get('anchor',0),limit)))
                    cursor.setPosition(max(0,min(position.get('cursor',0),limit)),QTextCursor.KeepAnchor)
                    selection=QTextEdit.ExtraSelection();selection.cursor=cursor
                    color=QColor(member['color']);color.setAlpha(55);selection.format.setBackground(color);selections.append(selection)
            card.editor.setExtraSelections(selections);card.editor.viewport().update()

    def refresh(self):
        if hasattr(self.w,'network_action'):
            self.w.network_action.setText(tr('联机 · {v0}',v0=len(self.members)) if self.members else tr('联机'))
        if hasattr(self.w,'network_action'):
            self.w.network_action.setToolTip(tr('单击管理联机；按住 F8 查看状态，松手收起。'))
        self.refresh_cards();self.w.update_tabs();self.changed.emit()
