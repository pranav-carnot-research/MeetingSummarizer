"""
SMRS (Secure Meeting Recording System) service.
Ported from encryption_flow/server.py — handles device connection,
RSA-2048 / AES-256 decryption, and secure audio ingestion.
"""

import os
import socket
import time
import struct
import warnings
from pathlib import Path
from typing import Optional

# Suppress Paramiko TripleDES deprecation warnings
warnings.filterwarnings("ignore", message=".*TripleDES.*")
warnings.filterwarnings("ignore", category=DeprecationWarning)

try:
    import paramiko
    PARAMIKO_AVAILABLE = True
except ImportError:
    PARAMIKO_AVAILABLE = False

try:
    from Crypto.PublicKey import RSA
    from Crypto.Cipher import AES, PKCS1_OAEP, PKCS1_v1_5
    CRYPTO_AVAILABLE = True
except ImportError:
    try:
        from Cryptodome.PublicKey import RSA
        from Cryptodome.Cipher import AES, PKCS1_OAEP, PKCS1_v1_5
        CRYPTO_AVAILABLE = True
    except ImportError:
        CRYPTO_AVAILABLE = False


# ── Paths ────────────────────────────────────────────────────────────────────
DECRYPTED_OUTPUT_DIR = Path(os.path.expanduser("~/decrypted_audio"))
DECRYPTED_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Defaults
PI_USER = "kavach"
PI_REC_DIR_TEMPLATE = "/home/{user}/recordings"


# ── State ────────────────────────────────────────────────────────────────────
class SmrsState:
    pi_ip: str = ""
    pi_user: str = PI_USER
    pi_rec_dir: str = PI_REC_DIR_TEMPLATE.format(user=PI_USER)
    ssh_password: Optional[str] = None
    ssh_authenticated: bool = False
    uploaded_key_content: Optional[str] = None
    uploaded_key_name: Optional[str] = None
    connection_mode: str = "ssh"  # "ssh" or "scan"


smrs_state = SmrsState()


# ── Crypto helpers ───────────────────────────────────────────────────────────
def decrypt_enc_file(enc_path: Path, private_key_data: str) -> Path:
    """
    Decrypt an .enc file produced by the Pi recorder.
    Supports two formats:
      A) 4-byte header [key_len] + [enc_key] + [16-byte IV] + [AES-256-CBC ciphertext]
      B) RSA-encrypted key block (key_len bytes) + [16-byte IV] + [AES-256-CBC ciphertext]
    Returns path to decrypted .wav file.
    """
    if not CRYPTO_AVAILABLE:
        raise RuntimeError("pycryptodome / pycryptodomex is not installed. Run: pip install pycryptodome")

    wav_out_name = enc_path.name.replace(".enc", "_decrypted.wav")
    wav_out_path = DECRYPTED_OUTPUT_DIR / wav_out_name

    private_key = RSA.import_key(private_key_data)
    rsa_key_bytes = private_key.size_in_bytes()

    with open(enc_path, "rb") as f_in:
        raw_data = f_in.read()

    if len(raw_data) < 16:
        raise ValueError(f"Encrypted file {enc_path.name} is corrupted or empty (size: {len(raw_data)} bytes).")

    errors = []

    # ── FORMAT A: 4-byte header [key_len] + [enc_key] + [16-byte IV] + [AES-256-CBC] ──
    try:
        if len(raw_data) >= 4:
            key_len = struct.unpack(">I", raw_data[:4])[0]
            if key_len in (128, 256, 512) and len(raw_data) >= 4 + key_len + 16:
                enc_aes_key = raw_data[4: 4 + key_len]
                iv = raw_data[4 + key_len: 4 + key_len + 16]
                ciphertext = raw_data[4 + key_len + 16:]
                cipher_rsa = PKCS1_OAEP.new(private_key)
                aes_key = cipher_rsa.decrypt(enc_aes_key)
                cipher_aes = AES.new(aes_key, AES.MODE_CBC, iv)
                plaintext = cipher_aes.decrypt(ciphertext)
                pad_len = plaintext[-1]
                if 1 <= pad_len <= 16:
                    plaintext = plaintext[:-pad_len]
                with open(wav_out_path, "wb") as f_out:
                    f_out.write(plaintext)
                return wav_out_path
    except Exception as e:
        errors.append(f"Format A failed: {e}")

    # ── FORMAT B: RSA block (rsa_key_bytes) + [16-byte IV] + [AES-256-CBC] ──
    try:
        if len(raw_data) >= rsa_key_bytes + 16:
            enc_aes_key = raw_data[:rsa_key_bytes]
            iv = raw_data[rsa_key_bytes: rsa_key_bytes + 16]
            ciphertext = raw_data[rsa_key_bytes + 16:]
            cipher_rsa = PKCS1_OAEP.new(private_key)
            aes_key = cipher_rsa.decrypt(enc_aes_key)
            cipher_aes = AES.new(aes_key, AES.MODE_CBC, iv)
            plaintext = cipher_aes.decrypt(ciphertext)
            pad_len = plaintext[-1]
            if 1 <= pad_len <= 16:
                plaintext = plaintext[:-pad_len]
            with open(wav_out_path, "wb") as f_out:
                f_out.write(plaintext)
            return wav_out_path
    except Exception as e:
        errors.append(f"Format B failed: {e}")

    raise ValueError(
        f"Could not decrypt {enc_path.name}. All format attempts failed:\n" + "\n".join(errors)
    )


# ── Device helpers ────────────────────────────────────────────────────────────
def scan_device_tcp(ip: str, port: int = 22, timeout: float = 2.0) -> dict:
    """TCP port scan to detect a device at ip:port."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        result = s.connect_ex((ip, port))
        s.close()
        if result == 0:
            return {"detected": True, "ip": ip, "port": port,
                    "message": f"Device detected at {ip}:{port}"}
        else:
            return {"detected": False, "ip": ip, "port": port,
                    "message": f"No device detected at {ip}:{port}"}
    except Exception as e:
        return {"detected": False, "ip": ip, "port": port,
                "message": f"Connection error scanning {ip}: {str(e)}"}


def connect_ssh(ip: str, user: str, password: str, rec_dir: Optional[str] = None) -> dict:
    """SSH-connect to device and persist credentials in state."""
    if not PARAMIKO_AVAILABLE:
        return {"success": False, "message": "paramiko is not installed. Run: pip install paramiko"}

    rec_dir = rec_dir or f"/home/{user}/recordings"
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(ip, port=22, username=user, password=password, timeout=5.0)
        ssh.close()

        smrs_state.pi_ip = ip
        smrs_state.pi_user = user
        smrs_state.pi_rec_dir = rec_dir
        smrs_state.ssh_password = password
        smrs_state.ssh_authenticated = True
        smrs_state.connection_mode = "ssh"

        return {
            "success": True,
            "message": f"SSH connected to {user}@{ip} — ready to ingest!",
            "ip": ip, "user": user, "rec_dir": rec_dir,
        }
    except Exception as e:
        smrs_state.ssh_authenticated = False
        smrs_state.ssh_password = None
        return {"success": False, "message": f"SSH connection failed: {str(e)}"}


def disconnect_device() -> dict:
    """Disconnect and reset device connection state, and wipe private key for security."""
    smrs_state.pi_ip = ""
    smrs_state.ssh_password = None
    smrs_state.ssh_authenticated = False
    smrs_state.uploaded_key_content = None
    smrs_state.uploaded_key_name = None
    return {"success": True, "message": "Disconnected from SMRS device and cleared private key."}


def clear_uploaded_key() -> dict:
    """Clear uploaded RSA key from memory."""
    smrs_state.uploaded_key_content = None
    smrs_state.uploaded_key_name = None
    return {"success": True, "message": "RSA private key cleared from memory."}


def run_ingest() -> dict:
    """
    Download .enc files from the Pi via SFTP, decrypt them, and wipe from Pi SD.
    Returns structured result with logs and list of decrypted filenames.
    """
    if not PARAMIKO_AVAILABLE:
        return {"success": False, "logs": ["❌ paramiko not installed."], "decrypted_count": 0, "files": []}
    if not CRYPTO_AVAILABLE:
        return {"success": False, "logs": ["❌ pycryptodome not installed."], "decrypted_count": 0, "files": []}

    logs = []

    if not smrs_state.uploaded_key_content:
        return {"success": False, "logs": ["❌ No private key uploaded."], "decrypted_count": 0, "files": []}

    if not smrs_state.ssh_authenticated or not smrs_state.ssh_password:
        return {"success": False, "logs": ["❌ SSH credentials not authenticated."], "decrypted_count": 0, "files": []}

    ip = smrs_state.pi_ip
    user = smrs_state.pi_user
    rec_dir = smrs_state.pi_rec_dir
    password = smrs_state.ssh_password

    logs.append(f"📡 Connecting to {user}@{ip}:{rec_dir}...")

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        ssh.connect(ip, port=22, username=user, password=password, timeout=5.0)
        sftp = ssh.open_sftp()

        try:
            remote_files = sftp.listdir(rec_dir)
        except IOError:
            logs.append(f"⚠️ Directory {rec_dir} not found on device.")
            sftp.close()
            ssh.close()
            return {"success": True, "logs": logs, "decrypted_count": 0, "files": []}

        enc_files = [f for f in remote_files if f.endswith(".enc")]

        if not enc_files:
            logs.append("ℹ️ No .enc files found in recordings folder on device.")
            sftp.close()
            ssh.close()
            return {"success": True, "logs": logs, "decrypted_count": 0, "files": []}

        decrypted_results = []

        for filename in enc_files:
            remote_path = f"{rec_dir}/{filename}"
            local_enc_path = DECRYPTED_OUTPUT_DIR / filename

            logs.append(f"📥 Downloading {filename}...")
            sftp.get(remote_path, str(local_enc_path))

            logs.append(f"🔓 Decrypting {filename} using {smrs_state.uploaded_key_name}...")
            try:
                wav_path = decrypt_enc_file(local_enc_path, smrs_state.uploaded_key_content)
                logs.append(f"✅ Decrypted → {wav_path.name}")
                os.remove(local_enc_path)

                logs.append(f"🧹 Wiping {filename} from device SD card...")
                sftp.remove(remote_path)
                logs.append("✨ Device SD card is clean and secure.")

                decrypted_results.append(wav_path.name)
            except Exception as e:
                logs.append(f"❌ Decryption failed for {filename}: {str(e)}")
                if local_enc_path.exists():
                    os.remove(local_enc_path)

        sftp.close()
        ssh.close()

        return {
            "success": True,
            "logs": logs,
            "decrypted_count": len(decrypted_results),
            "files": decrypted_results,
        }

    except Exception as e:
        logs.append(f"❌ Ingest error: {str(e)}")
        return {"success": False, "logs": logs, "decrypted_count": 0, "files": []}


def list_decrypted_files() -> list:
    """Return metadata for all decrypted .wav files."""
    files = []
    for filepath in DECRYPTED_OUTPUT_DIR.glob("*.wav"):
        stat = filepath.stat()
        files.append({
            "name": filepath.name,
            "size": stat.st_size,
            "size_mb": round(stat.st_size / (1024 * 1024), 2),
            "modified": time.ctime(stat.st_mtime),
            "url": f"/api/smrs/audio-files/{filepath.name}",
        })
    files.sort(key=lambda x: x["name"])
    return files
