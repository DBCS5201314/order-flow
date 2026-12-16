"""LAN-only, pinned TLS WebSockets. Server is authoritative, including locks."""
from copy import deepcopy
from dataclasses import dataclass,field
import hashlib
import hmac
import json
import ipaddress
import secrets
import time
from uuid import uuid4
from shiboken6 import isValid
from PySide6.QtCore import QObject,Signal,QTimer,QUrl,QCryptographicHash
from PySide6.QtNetwork import QHostAddress,QSslCertificate,QSslKey,QSsl,QSslConfiguration,QSslSocket,QAbstractSocket,QNetworkProxy
from PySide6.QtWebSockets import QWebSocket,QWebSocketServer
from app.models.document import clone,validate
from app.storage.toml_store import serialize,parse
from app.network.security import certificate,password_key,proof,parse_invite

MAX_MESSAGE = 8*1024*1024
MAX_PROJECT = 2*1024*1024
MAX_MEMBERS = 12
PROTOCOL = 3
COLORS = ['#2879C7','#A047AE','#15826D','#B76D16','#C44868','#6557BB',
          '#3B7791','#82622B','#A34E35','#477F39','#9C4080','#4A66A1']
GROUPS = ('orders','text_blocks','notes')


def shared_content(data):
    return {g:[{k:v for k,v in x.items() if k not in ('expanded','editor_height')} for x in data[g]] for g in GROUPS}


def chat_text(value):
    if not isinstance(value,str) or not value.strip() or len(value)>2000 or any(ord(c)<32 and c not in '\n\t' for c in value):
        raise ValueError('消息不能为空，且最多 2000 字。')
    return value.strip()



def wire(message):
    value=json.dumps(message,ensure_ascii=False,separators=(',',':'))
    if len(value.encode('utf-8'))>MAX_MESSAGE:
        raise ValueError('共享项目过大，当前联机版本最多支持 2 MiB 项目。')
    return value


def document_text(data):
    from app.storage.structured import grid_rows
    for block in data['text_blocks']:
        if block.get('of_table') is True and (block.get('of_image') or not grid_rows(block['content'])):
            raise ValueError('Invalid shared table')
    text=serialize(data)
    if len(text.encode('utf-8'))>MAX_PROJECT:
        raise ValueError('共享项目过大，当前联机版本最多支持 2 MiB 项目。')
    return text


def nickname(value):
    if not isinstance(value,str) or not value.strip() or len(value)>24 or any(ord(c)<32 for c in value):
        raise ValueError('昵称需要 1–24 个可见字符。')
    return value.strip()


@dataclass
class Peer:
    socket: object
    nonce: str = field(default_factory=lambda:secrets.token_hex(32))
    ident: str | None = None
    pong: float = field(default_factory=time.monotonic)
    seen: dict = field(default_factory=dict)
    presence_at: float = 0
    traffic_at: float = field(default_factory=time.monotonic)
    traffic: int = 0


class RoomHost(QObject):
    changed=Signal()
    patch=Signal(str,str,str,object)
    structure=Signal(object)
    presence=Signal(dict)
    chat=Signal(dict)
    failure=Signal(str)

    def __init__(self,data,name,password,mode='view',allow_export=False,parent=None):
        super().__init__(parent)
        if mode not in ('view','edit'):raise ValueError('无效房间模式。')
        self.data=clone(validate(data));document_text(data)
        self.salt=secrets.token_hex(16);self.key=password_key(password,self.salt)
        self.mode=mode;self.allow_export=bool(allow_export);self.revision=0
        self.host_saved=None;self.chat_times={}
        self.host_id=uuid4().hex
        self.members={self.host_id:dict(id=self.host_id,name=nickname(name),color=COLORS[0],role='host')}
        self.locks={};self.presences={};self.peers={};self.attempts={};self.flush=None
        self.accept_edits=None;self.deferred=[];self.deferred_bytes=0
        self.defer_timer=QTimer(self);self.defer_timer.setSingleShot(True);self.defer_timer.setInterval(50)
        self.defer_timer.timeout.connect(self._drain)
        self.server=QWebSocketServer('Order Flow',QWebSocketServer.SecureMode,self)
        self.server.setMaxPendingConnections(MAX_MEMBERS)
        self.server.newConnection.connect(self._connection)
        self.heartbeat=QTimer(self);self.heartbeat.setInterval(5000);self.heartbeat.timeout.connect(self._heartbeat)
        self.fingerprint=''
        self.stopping=False

    def listen(self,port=37631,address='0.0.0.0',material=None):
        if not QSslSocket.supportsSsl():raise ValueError('当前系统无法启用 TLS 加密，未启动联机。')
        cert,key,self.fingerprint=material or certificate()
        config=QSslConfiguration.defaultConfiguration()
        config.setProtocol(QSsl.TlsV1_2OrLater)
        config.setPeerVerifyMode(QSslSocket.VerifyNone)
        config.setLocalCertificate(QSslCertificate(cert))
        config.setPrivateKey(QSslKey(key,QSsl.Rsa))
        self.server.setSslConfiguration(config)
        if not self.server.listen(QHostAddress(address),port):
            raise OSError('无法创建房间，端口可能已被占用。')
        self.heartbeat.start()
        return self.server.serverPort()

    def invite(self,address='127.0.0.1'):
        return f'wss://{address}:{self.server.serverPort()}/#{self.fingerprint}'

    def snapshot(self,ack=None,origin=None):
        return dict(type='state',protocol=PROTOCOL,revision=self.revision,document=document_text(self.data),
            members=list(self.members.values()),locks=[dict(group=g,card=i,owner=o) for (g,i),o in self.locks.items()],
            mode=self.mode,allow_export=self.allow_export,ack=ack,origin=origin,host_saved=self.host_saved)

    def broadcast(self,message):
        if self.stopping:return
        payload=wire(message)
        for peer in list(self.peers.values()):
            if peer.ident and isValid(peer.socket) and peer.socket.state()==QAbstractSocket.ConnectedState:
                peer.socket.sendTextMessage(payload)

    def publish(self,data):
        validate(data);document_text(data)
        if data!=self.data:
            if shared_content(data)!=shared_content(self.data):self.host_saved=False
            self.data=clone(data);self.revision+=1
            valid={(g,x['id']) for g in GROUPS for x in data[g]}
            self.locks={k:v for k,v in self.locks.items() if k in valid}
            self.broadcast(self.snapshot());self.changed.emit()

    def saved(self):
        self.host_saved=True;self.broadcast(self.snapshot());self.changed.emit()

    def send_chat(self,ident,text):
        if self.stopping or ident not in self.members:raise ValueError('当前未连接房间。')
        text=chat_text(text);now=time.monotonic()
        times=[t for t in self.chat_times.get(ident,[]) if now-t<2]
        if len(times)>=5:raise ValueError('发送过快，请稍后再试。')
        self.chat_times[ident]=times+[now]
        from datetime import datetime,timezone
        member=self.members[ident]
        message=dict(type='chat',id=uuid4().hex,sender=ident,name=member['name'],color=member['color'],
            text=text,time=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        self.broadcast(message);self.chat.emit(message)

    def editable(self,ident):
        return ident==self.host_id or self.members.get(ident,{}).get('role')=='admin' or (self.mode=='edit' and self.members.get(ident,{}).get('role')=='editor')

    def lock(self,ident,group,card):
        key=(group,card)
        if not self.editable(ident) or group not in GROUPS or not any(x['id']==card for x in self.data[group]):return False
        if key in self.locks and self.locks[key]!=ident:return False
        self.locks[key]=ident;self.broadcast(self.snapshot());self.changed.emit();return True

    def unlock(self,ident,group=None,card=None):
        self.locks={k:v for k,v in self.locks.items() if not (v==ident and (group is None or k==(group,card)))}
        self.broadcast(self.snapshot());self.changed.emit()

    def permissions(self,mode=None,allow_export=None,member=None,role=None):
        if mode is not None:
            if mode not in ('view','edit'):raise ValueError('无效房间模式。')
            self.mode=mode
        if allow_export is not None:self.allow_export=bool(allow_export)
        if member is not None:
            if member==self.host_id or member not in self.members or role not in ('editor','viewer','admin'):return
            self.members[member]['role']=role
        self.locks={k:v for k,v in self.locks.items() if self.editable(v)}
        self.broadcast(self.snapshot());self.changed.emit()

    def kick(self,ident):
        for peer in list(self.peers.values()):
            if peer.ident==ident:peer.socket.close()

    def _connection(self):
        socket=self.server.nextPendingConnection()
        address=ipaddress.ip_address(socket.peerAddress().toString())
        if address.is_global or len(self.peers)>=MAX_MEMBERS-1:
            socket.close();socket.deleteLater();return
        socket.setMaxAllowedIncomingFrameSize(MAX_MESSAGE);socket.setMaxAllowedIncomingMessageSize(MAX_MESSAGE)
        peer=Peer(socket);self.peers[socket]=peer
        socket.textMessageReceived.connect(lambda message:self._receive(peer,message))
        socket.binaryMessageReceived.connect(lambda _:socket.close())
        socket.disconnected.connect(lambda:self._drop(peer))
        socket.pong.connect(lambda *args:setattr(peer,'pong',time.monotonic()))
        deadline=QTimer(socket);deadline.setSingleShot(True)
        deadline.timeout.connect(lambda:socket.close() if peer.ident is None else None);deadline.start(8000)
        socket.sendTextMessage(wire(dict(type='challenge',protocol=PROTOCOL,salt=self.salt,nonce=peer.nonce)))

    def _receive(self,peer,message):
        try:
            if len(message.encode('utf-8'))>MAX_MESSAGE:raise ValueError()
            msg=json.loads(message)
            if not isinstance(msg,dict):raise ValueError()
            now=time.monotonic()
            if now-peer.traffic_at>1:peer.traffic=0;peer.traffic_at=now
            peer.traffic+=1
            if peer.traffic>100:raise ValueError()
            if peer.ident is None:
                ip=peer.socket.peerAddress().toString()
                attempts=[x for x in self.attempts.get(ip,[]) if now-x<60]
                attempts.append(now);self.attempts[ip]=attempts
                if len(self.attempts)>256:self.attempts.pop(next(iter(self.attempts)))
                if len(attempts)>8 or msg.get('type')!='auth' or msg.get('protocol')!=PROTOCOL:raise ValueError()
                supplied=msg.get('proof')
                if not isinstance(supplied,str) or not hmac.compare_digest(supplied,proof(self.key,peer.nonce)):raise ValueError()
                name=nickname(msg.get('name'));peer.ident=uuid4().hex
                used={member['color'] for member in self.members.values()}
                color=next(value for value in COLORS if value not in used)
                self.members[peer.ident]=dict(id=peer.ident,name=name,color=color,
                    role='editor' if self.mode=='edit' else 'viewer')
                peer.socket.sendTextMessage(wire(dict(type='welcome',id=peer.ident)))
                self.broadcast(self.snapshot());self.changed.emit();return
            kind=msg.get('type')
            if kind=='lock':
                if self.flush:self.flush()
                if self.stopping:return
                ok=self.lock(peer.ident,msg.get('group'),msg.get('card'))
                peer.socket.sendTextMessage(wire(dict(type='lock_result',group=msg.get('group'),card=msg.get('card'),ok=ok)))
            elif kind=='unlock':self.unlock(peer.ident,msg.get('group'),msg.get('card'))
            elif kind in ('edit','structure'):self._edit(peer,msg)
            elif kind=='chat':
                try:self.send_chat(peer.ident,msg.get('text'))
                except ValueError as exc:peer.socket.sendTextMessage(wire(dict(type='chat_error',message=str(exc))))
            elif kind=='presence':
                if now-peer.presence_at<.08:return
                peer.presence_at=now;self.send_presence(peer.ident,msg)
            else:raise ValueError()
        except Exception:
            # Do not disclose authentication details or echo arbitrary peer text.
            peer.socket.sendTextMessage(wire(dict(type='error',message='连接请求无效或认证失败。')))
            peer.socket.close()

    def _edit(self,peer,msg):
        ident=msg.get('op');group=msg.get('group');card=msg.get('card');field=msg.get('field')
        if not isinstance(ident,str) or len(ident)>64 or not ident:raise ValueError()
        if self.accept_edits is not None and not self.accept_edits():
            if not any(p is peer and m.get('op')==ident for p,m in self.deferred):
                size=len(wire(msg).encode('utf-8'))
                if len(self.deferred)>=64 or self.deferred_bytes+size>MAX_MESSAGE:
                    self._reject(peer,ident);return
                self.deferred.append((peer,msg));self.deferred_bytes+=size
            self.defer_timer.start();return
        if ident in peer.seen:
            peer.socket.sendTextMessage(wire(self.snapshot(ident,peer.ident)));return
        if self.flush:self.flush()
        if self.stopping:return
        if msg.get('type')=='structure':
            self._structure(peer,msg);return
        item=next((x for x in self.data.get(group,[]) if x['id']==card),None) if group in GROUPS else None
        allowed=self.editable(peer.ident) and self.locks.get((group,card))==peer.ident
        if field=='color' and self.members.get(peer.ident,{}).get('role')!='admin':allowed=False
        if not allowed or item is None or field not in ('name','content','color') or (field=='content' and group=='orders'):
            self._reject(peer,ident);return
        if item.get(field)!=msg.get('expected'):
            self._reject(peer,ident);return
        candidate=clone(self.data);target=next(x for x in candidate[group] if x['id']==card)
        value=msg.get('value')
        if value is None and field=='color':target.pop(field,None)
        else:target[field]=value
        try:validate(candidate);document_text(candidate)
        except Exception:self._reject(peer,ident);return
        self.data=candidate;self.revision+=1;peer.seen[ident]=True;self.host_saved=False
        if len(peer.seen)>512:peer.seen.pop(next(iter(peer.seen)))
        self.patch.emit(group,card,field,value)
        self.broadcast(self.snapshot(ident,peer.ident));self.changed.emit()

    def _structure(self,peer,msg):
        """Compare-and-swap shared structure; never overwrite concurrent content."""
        ident=msg['op']
        if self.members.get(peer.ident,{}).get('role')!='admin':
            self._reject(peer,ident);return
        try:
            before,_=parse(msg['expected']);after,_=parse(msg['document'])
            document_text(before);document_text(after)
            if shared_content(before)!=shared_content(self.data):raise ValueError()
            candidate=clone(self.data)
            for group in GROUPS:
                previous={x['id']:x for x in self.data[group]}
                remaining={x['id']:x for x in after[group]}
                for card,item in previous.items():
                    target=remaining.get(card)
                    if target is not None:
                        # Field changes use the lock-checked edit command instead.
                        allowed={'parent_id','order_id','expanded','editor_height'}
                        if {k:v for k,v in item.items() if k not in allowed}!={k:v for k,v in target.items() if k not in allowed}:raise ValueError()
                    affected=target is None or any(item.get(f)!=target.get(f) for f in ('parent_id','order_id'))
                    if affected and self.locks.get((group,card),peer.ident)!=peer.ident:raise ValueError()
                other_ids={x['id'] for g in GROUPS if g!=group for x in self.data[g]}
                if any(x['id'] in other_ids for x in after[group]):raise ValueError()
                candidate[group]=clone(after[group])
                for item in candidate[group]:
                    if item['id'] in previous:
                        for key in ('expanded','editor_height'):
                            if key in previous[item['id']]:item[key]=previous[item['id']][key]
                            else:item.pop(key,None)
            validate(candidate);document_text(candidate)
        except Exception:
            self._reject(peer,ident);return
        self.data=candidate;self.revision+=1;self.host_saved=False;peer.seen[ident]=True
        if len(peer.seen)>512:peer.seen.pop(next(iter(peer.seen)))
        self.locks={key:owner for key,owner in self.locks.items()
            if any(x['id']==key[1] for x in self.data[key[0]])}
        self.structure.emit(clone(candidate))
        self.broadcast(self.snapshot(ident,peer.ident));self.changed.emit()

    def _drain(self):
        if self.accept_edits is not None and not self.accept_edits():
            self.defer_timer.start();return
        commands=self.deferred;self.deferred=[];self.deferred_bytes=0
        for peer,msg in commands:
            if peer.socket in self.peers:
                try:self._edit(peer,msg)
                except Exception:peer.socket.close()

    def _reject(self,peer,ident):
        peer.socket.sendTextMessage(wire(dict(type='rejected',op=ident)))
        peer.socket.sendTextMessage(wire(self.snapshot()))

    def send_presence(self,ident,message):
        # In sharing mode only the presenter broadcasts a position.
        if self.mode=='view' and not self.editable(ident):return
        group=message.get('group');card=message.get('card')
        if group not in GROUPS or not any(x['id']==card for x in self.data[group]):return
        cursor=message.get('cursor',0);anchor=message.get('anchor',cursor)
        if type(cursor) is not int or type(anchor) is not int or not 0<=cursor<=20_000_000 or not 0<=anchor<=20_000_000:return
        record=dict(type='presence',id=ident,group=group,card=card,cursor=cursor,anchor=anchor)
        mouse=message.get('mouse')
        if type(mouse) is int and 0<=mouse<=20_000_000:record['mouse']=mouse
        self.presences[ident]=record;self.presence.emit(record);self.broadcast(record)

    def _drop(self,peer):
        if not isValid(self):return
        self.peers.pop(peer.socket,None)
        if peer.ident:
            self.chat_times.pop(peer.ident,None)
            self.members.pop(peer.ident,None);self.presences.pop(peer.ident,None)
            if not self.stopping:self.unlock(peer.ident)
        if isValid(peer.socket):peer.socket.deleteLater()

    def _heartbeat(self):
        for peer in list(self.peers.values()):
            if time.monotonic()-peer.pong>20:peer.socket.close()
            else:peer.socket.ping()

    def stop(self):
        self.stopping=True
        self.defer_timer.stop();self.deferred=[];self.deferred_bytes=0
        self.heartbeat.stop();self.server.close()
        for peer in list(self.peers.values()):
            if isValid(peer.socket):peer.socket.close()
        self.peers.clear();self.locks.clear()


class RoomClient(QObject):
    state=Signal(dict)
    changed=Signal()
    presence=Signal(dict)
    chat=Signal(dict)
    lock_result=Signal(str,str,bool)
    failure=Signal(str)
    disconnected=Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.socket=QWebSocket(parent=self)
        self.socket.setProxy(QNetworkProxy(QNetworkProxy.NoProxy))
        self.socket.setMaxAllowedIncomingFrameSize(MAX_MESSAGE);self.socket.setMaxAllowedIncomingMessageSize(MAX_MESSAGE)
        self.socket.sslErrors.connect(self._ssl_errors)
        self.socket.connected.connect(self._connected)
        self.socket.textMessageReceived.connect(self._receive)
        self.socket.disconnected.connect(self._disconnected)
        self.socket.errorOccurred.connect(lambda *args:self.failure.emit('无法连接房间，请检查地址、密码、防火墙与房主状态。'))
        self.timer=QTimer(self);self.timer.setInterval(5000);self.timer.timeout.connect(self._heartbeat)
        self.deadline=QTimer(self);self.deadline.setSingleShot(True);self.deadline.timeout.connect(self._timeout)
        self.ident=None;self.ready=False;self.revision=-1;self.pending={};self.rejected=[];self.last_pong=time.monotonic()
        self.socket.pong.connect(lambda *args:setattr(self,'last_pong',time.monotonic()))

    def join(self,invite,name,password):
        endpoint,self.pin=parse_invite(invite);self.name=nickname(name)
        password_key(password,'00'*16) # Validate before opening a socket.
        self.password=password
        self.ident=None;self.ready=False;self.revision=-1
        config=QSslConfiguration.defaultConfiguration();config.setProtocol(QSsl.TlsV1_2OrLater)
        self.socket.setSslConfiguration(config);self.socket.open(QUrl(endpoint));self.deadline.start(10000)

    def _fingerprint(self):
        return bytes(self.socket.sslConfiguration().peerCertificate().digest(QCryptographicHash.Sha256).toHex()).decode('ascii')

    def _ssl_errors(self,errors):
        if hmac.compare_digest(self._fingerprint(),self.pin):self.socket.ignoreSslErrors(errors)
        else:
            self.failure.emit('房间证书指纹不匹配，连接已中止。');self.socket.abort()

    def _connected(self):
        if not hmac.compare_digest(self._fingerprint(),self.pin):
            self.failure.emit('房间证书指纹不匹配，连接已中止。');self.socket.abort();return
        self.last_pong=time.monotonic();self.timer.start()

    def send(self,message):
        if self.socket.state()!=QAbstractSocket.ConnectedState:return False
        self.socket.sendTextMessage(wire(message));return True

    def _receive(self,message):
        try:
            msg=json.loads(message)
            if not isinstance(msg,dict):raise ValueError()
            kind=msg.get('type')
            if kind=='challenge':
                if msg.get('protocol')!=PROTOCOL:
                    self.failure.emit('联机协议版本不同，请所有成员更新到同一版本。');self.stop();return
                key=password_key(self.password,msg['salt']);self.password=''
                self.send(dict(type='auth',protocol=PROTOCOL,name=self.name,proof=proof(key,msg['nonce'])))
            elif kind=='welcome':self.ident=msg['id']
            elif kind=='state':
                if self.ident is None or msg.get('protocol')!=PROTOCOL or type(msg.get('revision')) is not int:raise ValueError()
                if msg['revision']<self.revision:return
                data,_=parse(msg['document']);document_text(data)
                members=msg.get('members');locks=msg.get('locks')
                if not isinstance(members,list) or not 1<=len(members)<=MAX_MEMBERS or not isinstance(locks,list) or len(locks)>50000:raise ValueError()
                if msg.get('mode') not in ('view','edit') or type(msg.get('allow_export')) is not bool:raise ValueError()
                import re
                ids=set()
                for member in members:
                    if not isinstance(member,dict) or not isinstance(member.get('id'),str) or len(member['id'])!=32:raise ValueError()
                    nickname(member.get('name'))
                    if member['id'] in ids or member.get('role') not in ('host','editor','viewer','admin') or not re.fullmatch('#[0-9a-fA-F]{6}',member.get('color','')):raise ValueError()
                    ids.add(member['id'])
                for lock in locks:
                    if not isinstance(lock,dict) or lock.get('group') not in GROUPS or not isinstance(lock.get('card'),str) or lock.get('owner') not in ids:raise ValueError()
                if self.ident not in ids:raise ValueError()
                if msg.get('host_saved') is not None and type(msg['host_saved']) is not bool:raise ValueError()
                if msg.get('origin')==self.ident:self.pending.pop(msg.get('ack'),None)
                self.revision=msg['revision'];self.ready=True;self.deadline.stop()
                msg['data']=data;self.state.emit(msg);self.changed.emit()
            elif kind=='chat':
                if not self.ready:raise ValueError()
                import re
                chat_text(msg.get('text'));nickname(msg.get('name'))
                if any(not isinstance(msg.get(k),str) or len(msg[k])!=32 for k in ('id','sender')):raise ValueError()
                if not re.fullmatch('#[0-9a-fA-F]{6}',msg.get('color','')) or not isinstance(msg.get('time'),str) or len(msg['time'])>40:raise ValueError()
                self.chat.emit(msg)
            elif kind=='chat_error':self.failure.emit('聊天消息未发送，请检查长度或稍后再试。')
            elif kind=='lock_result':self.lock_result.emit(msg['group'],msg['card'],msg['ok'] is True)
            elif kind=='presence':
                if not isinstance(msg.get('id'),str) or msg.get('group') not in GROUPS or not isinstance(msg.get('card'),str):raise ValueError()
                if any(type(msg.get(key,0)) is not int or not 0<=msg.get(key,0)<=20_000_000 for key in ('cursor','anchor','mouse')):raise ValueError()
                self.presence.emit(msg)
            elif kind=='rejected':
                command=self.pending.pop(msg.get('op'),None)
                if command:self.rejected.append(command)
                self.failure.emit('修改未被接收：权限、编辑锁或内容版本已改变。未同步内容已保留。')
            elif kind=='error':self.failure.emit('房间认证或请求失败，请核对密码。')
            else:raise ValueError()
        except Exception:
            self.failure.emit('房间数据无效，已停止同步以保护本地内容。');self.socket.close()

    def edit(self,group,card,field,expected,value):
        command=dict(type='edit',op=uuid4().hex,group=group,card=card,field=field,expected=expected,value=value)
        if not self.ready:raise ValueError('连接已中断，未发送修改。')
        self.pending[command['op']]=command;self.send(command);self.changed.emit()

    def change_structure(self,before,after):
        if not self.ready:raise ValueError('连接已中断，未发送修改。')
        command=dict(type='structure',op=uuid4().hex,expected=document_text(before),document=document_text(after))
        wire(command)
        self.pending[command['op']]=command
        if not self.send(command):raise ValueError('连接已中断，未发送修改。')
        self.changed.emit()

    def _disconnected(self):
        self.timer.stop();self.deadline.stop();self.ready=False;self.password=''
        self.disconnected.emit();self.changed.emit()

    def _heartbeat(self):
        if time.monotonic()-self.last_pong>20:self.socket.abort()
        else:self.socket.ping()

    def _timeout(self):
        self.failure.emit('连接超时，请检查局域网与防火墙。');self.socket.abort()

    def stop(self):
        self.timer.stop();self.deadline.stop();self.socket.close()
