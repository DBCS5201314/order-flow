"""Opt-in frozen-runtime test. Binds only loopback, never real user settings."""
import json
from pathlib import Path
import platform
import sys
import time
from PySide6.QtCore import QTimer
from app.network.room import RoomHost,RoomClient
from app.models.document import blank,uid,clone


def run(app,report):
    data=blank();order=uid();first=uid();second=uid()
    data['orders']=[dict(id=order,name='Network Smoke',expanded=True)]
    data['text_blocks']=[dict(id=i,order_id=order,name=name,content='',expanded=True) for i,name in [(first,'one'),(second,'two')]]
    report=Path(report).resolve();started=time.monotonic();host=None;clients=[];chats=[[],[]];saved_states=[[],[]];phase={'value':0}
    def finish(status):
        timer.stop()
        for client in clients:client.stop()
        if host:host.stop()
        report.parent.mkdir(parents=True,exist_ok=True)
        report.write_text(json.dumps(dict(status=status,version=app.applicationVersion(),frozen=bool(getattr(sys,'frozen',False)),
            platform=platform.platform(),checks=['pinned-TLS','password-auth','three-members','exclusive-card-locks','parallel-edits','server-readonly-permissions','authenticated-room-chat','host-save-status','administrator-structure-in-readonly']),indent=2)+'\n',encoding='utf-8')
        app.exit(0 if status=='passed' else 1)
    timer=QTimer();timer.setInterval(25)
    try:
        host=RoomHost(data,'Host','network-smoke-password','edit');host.listen(0,'127.0.0.1')
        for index in range(2):
            client=RoomClient();clients.append(client)
            client.chat.connect(chats[index].append);client.state.connect(lambda msg,i=index:saved_states[i].append(msg.get('host_saved')))
            client.join(host.invite(),'Client '+str(index),'network-smoke-password')
        def check():
            try:
                if time.monotonic()-started>15:finish('failed');return
                if phase['value']==0 and all(c.ready for c in clients):
                    assert len(host.members)==3
                    clients[0].send(dict(type='lock',group='text_blocks',card=first));phase['value']=1
                elif phase['value']==1 and ('text_blocks',first) in host.locks:
                    if host.locks[('text_blocks',first)]!=clients[0].ident:finish('failed');return
                    clients[1].send(dict(type='lock',group='text_blocks',card=first))
                    clients[1].send(dict(type='lock',group='text_blocks',card=second));phase['value']=2
                elif phase['value']==2 and host.locks.get(('text_blocks',second))==clients[1].ident:
                    clients[0].edit('text_blocks',first,'content','','one');clients[1].edit('text_blocks',second,'content','','two');phase['value']=3
                elif phase['value']==3 and all(not c.pending for c in clients) and [x['content'] for x in host.data['text_blocks']]==['one','two']:
                    host.permissions(mode='view');clients[0].edit('text_blocks',first,'content','one','forbidden');phase['value']=4
                elif phase['value']==4 and clients[0].rejected:
                    assert host.data['text_blocks'][0]['content']=='one' and not host.locks
                    clients[1].send(dict(type='chat',text='read-only chat smoke'));host.saved();phase['value']=5
                elif phase['value']==5 and all(chats) and all(values and values[-1] is True for values in saved_states):
                    assert all(m[0]['sender']==clients[1].ident and m[0]['text']=='read-only chat smoke' for m in chats)
                    host.permissions(member=clients[1].ident,role='admin')
                    before=clone(host.data);after=clone(before)
                    after['orders'].append(dict(id=uid(),name='Admin smoke',expanded=True))
                    clients[1].change_structure(before,after);phase['value']=6
                elif phase['value']==6 and not clients[1].pending and len(host.data['orders'])==2:
                    assert not clients[1].rejected and host.data['orders'][-1]['name']=='Admin smoke'
                    finish('passed')
            except Exception:finish('failed')
        timer.timeout.connect(check);timer.start()
    except Exception:
        QTimer.singleShot(0,lambda:finish('failed'))
    return app.exec()
