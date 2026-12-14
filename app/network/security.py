"""Ephemeral room certificates and explicit SHA-256 certificate pinning."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import re
from urllib.parse import urlsplit


def certificate():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
    key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Order Flow LAN Room')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=7))
        .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
        .sign(key,hashes.SHA256()))
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()),
            cert.fingerprint(hashes.SHA256()).hex())


def password_key(password,salt):
    if not isinstance(password,str) or not 6 <= len(password) <= 128:
        raise ValueError('房间密码需要 6–128 个字符。')
    return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),bytes.fromhex(salt),120000)


def proof(key,nonce):
    return hmac.new(key,bytes.fromhex(nonce),hashlib.sha256).hexdigest()


def parse_invite(value):
    url = urlsplit(value.strip())
    if url.scheme != 'wss' or url.username or url.password or url.query or url.path not in ('','/'):
        raise ValueError('请输入房主提供的完整加密邀请链接。')
    try:
        address = ipaddress.ip_address(url.hostname or '')
        port = url.port
    except ValueError:
        raise ValueError('邀请链接中的局域网地址无效。') from None
    if address.version != 4 or address.is_global or address.is_multicast or address.is_unspecified or port is None:
        raise ValueError('仅支持局域网或本机 IPv4 地址。')
    if not re.fullmatch('[0-9a-fA-F]{64}',url.fragment):
        raise ValueError('邀请链接必须包含房间证书指纹，请向房主核对。')
    return f'wss://{address}:{port}/',url.fragment.lower()
