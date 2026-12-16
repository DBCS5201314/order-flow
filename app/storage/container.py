"""OFD2. No archive member is extracted to disk. History lives outside the LAN model."""
import base64
import io
import json
import os
from hashlib import sha256
from zipfile import ZIP_DEFLATED, ZipFile
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.exceptions import InvalidTag
from app.models.document import DocumentError, clone, validate, valid_uuid

MAGIC=b'OFDE\x01'
LIMIT=128*1024*1024

class Locked(DocumentError):
    pass


def derive(password,salt=None):
    if not password:raise Locked('Password required / 需要密码')
    salt=salt or os.urandom(16)
    return salt,Scrypt(salt=salt,length=32,n=32768,r=8,p=1).derive(password.encode('utf-8'))


def seal(raw,secret):
    if not secret:return raw
    salt,key=secret
    nonce=os.urandom(12)
    header=MAGIC+salt+nonce
    return header+AESGCM(key).encrypt(nonce,raw,header)


def unlock(raw,password=None,secret=None):
    if not raw.startswith(MAGIC):return raw,None
    if len(raw)<49:raise DocumentError('Truncated OFD')
    if secret is None or secret[0]!=raw[5:21]:secret=derive(password,raw[5:21])
    try:return AESGCM(secret[1]).decrypt(raw[21:33],raw[33:],raw[:33]),secret
    except InvalidTag as exc:raise Locked('密码错误或文件损坏 / Incorrect password or damaged file') from exc


def encode(data,history,syntax,secret):
    from app.storage.toml_store import serialize
    buffer=io.BytesIO()
    seen=set()
    with ZipFile(buffer,'w',ZIP_DEFLATED) as z:
        def document(source,path,original=None):
            doc=clone(source)
            for b in doc['text_blocks']+doc['notes']:
                raw=b['content'].encode()
                if b.get('of_image') is True:
                    prefix,body=b['content'].split(',',1)
                    raw=prefix.encode('ascii')+b','+base64.b64decode(body,validate=True)
                digest=sha256(raw).hexdigest()
                if digest not in seen:
                    z.writestr('objects/'+digest,raw)
                    seen.add(digest)
                b['content']=digest
            z.writestr(path,serialize(doc,original))
        document(data,'document.toml',syntax)
        index=[]
        for entry in history:
            index.append({k:v for k,v in entry.items() if k!='data'})
            document(entry['data'],'history/'+entry['id']+'.toml')
        z.writestr('manifest.json',json.dumps({'format':2,'history':index},ensure_ascii=False))
    return seal(buffer.getvalue(),secret)


def decode(raw,password=None,secret=None):
    from app.storage.toml_store import parse
    raw,secret=unlock(raw,password,secret)
    if not raw.startswith(b'PK'):
        data,syntax=parse(raw.decode('utf-8-sig'))
        return data,syntax,[],secret
    with ZipFile(io.BytesIO(raw)) as z:
        members=z.infolist()
        if len(members)>110000 or len(set(z.namelist()))!=len(members) or sum(i.file_size for i in members)>LIMIT:
            raise DocumentError('Invalid or oversized archive')
        manifest=json.loads(z.read('manifest.json'))
        if manifest.get('format')!=2:raise DocumentError('Unsupported OFD format')
        cache={}
        budget=LIMIT
        def document(path):
            nonlocal budget
            doc,syntax=parse(z.read(path).decode('utf-8'))
            for b in doc['text_blocks']+doc['notes']:
                digest=b['content']
                image=b.get('of_image') is True
                if len(digest)!=64:raise DocumentError('Invalid object reference')
                if (digest,image) not in cache:
                    value=z.read('objects/'+digest)
                    if sha256(value).hexdigest()!=digest:raise DocumentError('Damaged OFD object')
                    if image:
                        header,body=value.split(b',',1)
                        value=header+b','+base64.b64encode(body)
                    budget-=len(value)
                    if budget<0:raise DocumentError('Expanded document exceeds 128 MiB')
                    cache[digest,image]=value.decode('utf-8')
                b['content']=cache[digest,image]
            return validate(doc),syntax
        data,syntax=document('document.toml')
        history=manifest['history']
        seen=set()
        for entry in history:
            key=entry['id']
            if not valid_uuid(key) or key in seen or not all(isinstance(entry.get(k),str) for k in ('name','note','at')):
                raise DocumentError('Invalid version index')
            seen.add(key)
            entry['data']=document('history/'+key+'.toml')[0]
        return data,syntax,history,secret
