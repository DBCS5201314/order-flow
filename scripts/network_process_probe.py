"""Exercise three real processes over pinned TLS loopback; no user files used."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def digest(data):
    # Compare semantic values, not TOML trivia retained by parsed datetime items.
    canonical=json.dumps(data,sort_keys=True,separators=(',',':'),default=lambda value:value.isoformat())
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def child(role,folder):
    from PySide6.QtCore import QCoreApplication,QTimer
    from app.network.room import RoomHost,RoomClient,document_text
    from app.models.document import blank,uid
    app=QCoreApplication([]);state={};started=time.monotonic()
    folder=Path(folder)
    if role=='host':
        data=blank();root=uid()
        data['orders']=[dict(id=root,name='Process Test',expanded=True)]
        data['text_blocks']=[dict(id=uid(),order_id=root,name=name,content='',expanded=True) for name in ['one','two']]
        room=RoomHost(data,'Host','loopback-probe-password','edit',True);room.listen(0,'127.0.0.1')
        (folder/'ready.json').write_text(json.dumps(dict(invite=room.invite(),cards=[x['id'] for x in data['text_blocks']])),encoding='utf-8')
        def check():
            if [x['content'] for x in room.data['text_blocks']]==['client-one','client-two']:
                if 'finish' not in state:state['finish']=time.monotonic()+.5
                if time.monotonic()>=state['finish']:
                    (folder/'host.json').write_text(json.dumps(dict(status='passed',pid=os.getpid(),hash=digest(room.data))),encoding='utf-8')
                    room.stop();app.quit()
            if time.monotonic()-started>20:room.stop();app.exit(1)
    else:
        info=json.loads((folder/'ready.json').read_text(encoding='utf-8'));room=RoomClient();index=0 if role=='one' else 1
        ident=info['cards'][index]
        def changed(message):state['message']=message
        room.state.connect(changed)
        room.lock_result.connect(lambda g,i,ok:room.edit(g,i,'content','','client-'+role) if ok else None)
        room.join(info['invite'],'Client '+role,'loopback-probe-password')
        def check():
            if room.ready and not state.get('requested'):
                state['requested']=True;room.send(dict(type='lock',group='text_blocks',card=ident))
            message=state.get('message')
            if message and not room.pending and [x['content'] for x in message['data']['text_blocks']]==['client-one','client-two']:
                (folder/(role+'.json')).write_text(json.dumps(dict(status='passed',pid=os.getpid(),hash=digest(message['data']))),encoding='utf-8')
                room.stop();app.quit()
            if time.monotonic()-started>20:room.stop();app.exit(1)
    timer=QTimer();timer.setInterval(25);timer.timeout.connect(check);timer.start()
    return app.exec()


def run(report):
    processes=[]
    with tempfile.TemporaryDirectory(prefix='orderflow-lan-probe-') as folder:
        try:
            def start(role):
                process=subprocess.Popen([sys.executable,__file__,'--role',role,'--folder',folder],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                processes.append(process);return process
            host=start('host');deadline=time.monotonic()+10
            while not (Path(folder)/'ready.json').exists():
                if host.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Loopback host failed to start')
                time.sleep(.03)
            start('one');start('two')
            for process in processes:
                output,error=process.communicate(timeout=25)
                if process.returncode:raise RuntimeError('A loopback child process failed: '+error.decode('utf-8',errors='replace')[-1000:])
            results={role:json.loads((Path(folder)/(role+'.json')).read_text(encoding='utf-8')) for role in ['host','one','two']}
            assert len({x['pid'] for x in results.values()})==3
            assert len({x['hash'] for x in results.values()})==1
            result=dict(status='passed',transport='TLS WebSocket / IPv4 loopback',processes=results)
        finally:
            for process in processes:
                if process.poll() is None:process.kill();process.communicate()
    Path(report).parent.mkdir(parents=True,exist_ok=True)
    Path(report).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--role',choices=['host','one','two']);parser.add_argument('--folder');parser.add_argument('--report',default='reports/network-multiprocess.json');args=parser.parse_args()
    if args.role:raise SystemExit(child(args.role,args.folder))
    print(json.dumps(run(args.report),indent=2))
