"""
Encryption for the site's per-user file lists.

Nothing in the repo or on the published page can unlock a user's files
without that user's password:

* Each user has a P-256 key pair. The private key is encrypted with a key
  derived from their password (PBKDF2-SHA256, 600k iterations, random salt)
  and stored, with the public key, in data/users.json. add_user.py makes these.
  The KDF input is the hex SHA-256 of the password: this let accounts made
  under the old scheme (which stored that hash) move over without anyone
  re-entering a password. New accounts never store the hash anywhere.
* At build time the file list is encrypted to the user's *public* key
  (ephemeral ECDH + HKDF-SHA256 + AES-256-GCM), so the build never needs
  passwords or any secret.
* In the browser, the password unwraps the private key, which decrypts the
  list. A wrong password fails the AES-GCM check.

Users are listed on the page under a hash of their username, so the page
doesn't show who has an account.
"""
import base64
import hashlib
import json
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

PBKDF2_ITERATIONS = 600_000
HKDF_INFO = b'fileshare-v2'


def b64(data):
    return base64.b64encode(data).decode('ascii')


def unb64(text):
    return base64.b64decode(text)


def user_id(username):
    """Public, non-reversible label for a username (must match the page's JS)."""
    return hashlib.sha256(('fileshare|' + username.strip().lower()).encode()).hexdigest()


def password_hash(password):
    return hashlib.sha256(password.encode('utf-8')).hexdigest()


def _password_key(pw_hash, salt, iterations):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations)
    return kdf.derive(pw_hash.encode('ascii'))


def new_credentials(password):
    """Key material for data/users.json. Contains no secret usable without the password."""
    return credentials_from_hash(password_hash(password))


def credentials_from_hash(pw_hash):
    """Same as new_credentials, from the SHA-256 hex of the password."""
    salt = os.urandom(16)
    private_key = ec.generate_private_key(ec.SECP256R1())
    pkcs8 = private_key.private_bytes(serialization.Encoding.DER,
                                      serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption())
    iv = os.urandom(12)
    wrapped = iv + AESGCM(_password_key(pw_hash, salt, PBKDF2_ITERATIONS)).encrypt(iv, pkcs8, None)
    public = private_key.public_key().public_bytes(serialization.Encoding.DER,
                                                   serialization.PublicFormat.SubjectPublicKeyInfo)
    return {
        'salt': b64(salt),
        'iterations': PBKDF2_ITERATIONS,
        'public_key': b64(public),
        'wrapped_private_key': b64(wrapped),
    }


def has_credentials(cfg):
    return all(cfg.get(k) for k in ('salt', 'iterations', 'public_key', 'wrapped_private_key'))


def fingerprint(cfg, payload):
    """Changes only when the user's keys or their file list change."""
    plain = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(cfg['public_key'].encode() + cfg['wrapped_private_key'].encode() + plain).hexdigest()


def seal(cfg, payload):
    """Encrypt payload (JSON-serialisable) so only this user's password can open it."""
    public_key = serialization.load_der_public_key(unb64(cfg['public_key']))
    ephemeral = ec.generate_private_key(ec.SECP256R1())
    shared = ephemeral.exchange(ec.ECDH(), public_key)
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=HKDF_INFO).derive(shared)
    iv = os.urandom(12)
    plain = json.dumps(payload, separators=(',', ':')).encode()
    ephemeral_raw = ephemeral.public_key().public_bytes(serialization.Encoding.X962,
                                                        serialization.PublicFormat.UncompressedPoint)
    return {
        's': cfg['salt'],
        'n': int(cfg['iterations']),
        'w': cfg['wrapped_private_key'],
        'e': b64(ephemeral_raw),
        'c': b64(iv + AESGCM(key).encrypt(iv, plain, None)),
        'h': fingerprint(cfg, payload),
    }


def open_sealed(entry, password):
    """Python mirror of the browser's decryption, used for self-checks."""
    kek = _password_key(password_hash(password), unb64(entry['s']), entry['n'])
    w = unb64(entry['w'])
    pkcs8 = AESGCM(kek).decrypt(w[:12], w[12:], None)
    private_key = serialization.load_der_private_key(pkcs8, password=None)
    ephemeral = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(entry['e']))
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=HKDF_INFO).derive(
        private_key.exchange(ec.ECDH(), ephemeral))
    c = unb64(entry['c'])
    return json.loads(AESGCM(key).decrypt(c[:12], c[12:], None))
