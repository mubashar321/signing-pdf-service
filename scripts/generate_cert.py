"""
One-time setup: generates a self-signed RSA certificate for PDF signing.

Run from the service root:
    python scripts/generate_cert.py

For production, replace these files with a certificate issued by a real CA
(e.g. Let's Encrypt or your organisation's internal CA).
"""
import datetime
import pathlib

from cryptography import x509
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CERTS_DIR = pathlib.Path("certs")
CERTS_DIR.mkdir(exist_ok=True)

KEY_PATH  = CERTS_DIR / "signing.key.pem"
CERT_PATH = CERTS_DIR / "signing.cert.pem"

# Generate 2048-bit RSA key
key = rsa.generate_private_key(
    public_exponent=65537,
    key_size=2048,
    backend=default_backend(),
)

KEY_PATH.write_bytes(
    key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
)

subject = issuer = x509.Name([
    x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
    x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Tribeawl"),
    x509.NameAttribute(NameOID.COMMON_NAME, "Tribeawl Document Signing"),
])

cert = (
    x509.CertificateBuilder()
    .subject_name(subject)
    .issuer_name(issuer)
    .public_key(key.public_key())
    .serial_number(x509.random_serial_number())
    .not_valid_before(datetime.datetime.utcnow())
    .not_valid_after(datetime.datetime.utcnow() + datetime.timedelta(days=3650))
    .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
    .add_extension(
        x509.KeyUsage(
            digital_signature=True, content_commitment=True,  # non-repudiation
            key_encipherment=False, data_encipherment=False,
            key_agreement=False, key_cert_sign=False,
            crl_sign=False, encipher_only=False, decipher_only=False,
        ),
        critical=True,
    )
    .add_extension(
        x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]),
        critical=False,
    )
    .sign(key, hashes.SHA256(), default_backend())
)

CERT_PATH.write_bytes(cert.public_bytes(serialization.Encoding.PEM))

print(f"✓ Private key  → {KEY_PATH}")
print(f"✓ Certificate  → {CERT_PATH}")
print()
print("Add certs/ to .gitignore — never commit these files.")
