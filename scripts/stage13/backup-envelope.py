"""Existing T06 authenticated envelope reader, reused unchanged for T10."""
import base64
import hashlib
import io
import json
from pathlib import Path
import struct
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes

def open_envelope(path,keyfile,max_plaintext=512*1024**2):
    size=Path(path).stat().st_size
    if size<24 or size>max_plaintext+65560:raise ValueError('BACKUP_SIZE_LIMIT')
    with Path(path).open('rb') as f:
        prefix=f.read(8)
        if prefix[:4]!=b'VBK1':raise ValueError('BACKUP_FORMAT')
        length=struct.unpack('>I',prefix[4:])[0]
        if not 1<=length<=65536 or size<8+length+16:raise ValueError('BACKUP_HEADER_LENGTH')
        header=f.read(length);metadata=json.loads(header)
        if metadata.get('cipher')!='AES-256-GCM' or metadata.get('key_wrap')!='RSA-OAEP-SHA256':raise ValueError('BACKUP_ALGORITHM')
        key=serialization.load_pem_private_key(Path(keyfile).read_bytes(),password=None)
        aes=key.decrypt(base64.b64decode(metadata['wrapped_key'],validate=True),padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
        nonce=base64.b64decode(metadata['nonce'],validate=True)
        if len(aes)!=32 or len(nonce)!=12:raise ValueError('BACKUP_KEY_LENGTH')
        f.seek(-16,2);tag=f.read(16);f.seek(8+length)
        decryptor=Cipher(algorithms.AES(aes),modes.GCM(nonce,tag)).decryptor();decryptor.authenticate_additional_data(prefix+header)
        remaining=size-(8+length)-16;out=io.BytesIO();h=hashlib.sha256()
        while remaining:
            b=f.read(min(1048576,remaining));remaining-=len(b)
            if not b:raise ValueError('BACKUP_TRUNCATED')
            plain=decryptor.update(b);out.write(plain);h.update(plain)
            if out.tell()>max_plaintext:raise ValueError('RESTORE_MEMORY_LIMIT')
        tail=decryptor.finalize();out.write(tail);h.update(tail)
        # Only release plaintext AFTER authentication succeeds; never send unauthenticated bytes to pg_restore.
        plain=out.getvalue()
        if not plain.startswith(b'PGDMP'):raise ValueError('DECRYPTED_ARCHIVE_FORMAT')
        return plain,metadata,h.hexdigest()
