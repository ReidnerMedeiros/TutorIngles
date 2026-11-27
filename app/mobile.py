"""Apoio ao modo celular: descobrir o IP do notebook e criar um certificado HTTPS proprio.

O Chrome do Android so libera a camera ao vivo em paginas HTTPS (ou localhost). Como o notebook
nao tem um dominio, o servidor usa um certificado autoassinado, e o Chrome mostra um aviso uma vez.
"""
from __future__ import annotations

import datetime
import ipaddress
import socket
from pathlib import Path


def lan_ips() -> list[str]:
    """IPv4 privados do notebook, os mais provaveis primeiro (hotspot do Windows, depois 192.168.x)."""
    found: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # nao envia nada, so descobre a interface de saida
        found.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    ips = [i for i in found if not i.startswith("127.") and not i.startswith("169.254.")]

    def rank(ip: str) -> tuple:
        if ip == "192.168.137.1":  # hotspot movel do Windows
            return (0, ip)
        if ip.startswith("192.168."):
            return (1, ip)
        if ip.startswith("10."):
            return (2, ip)
        return (3, ip)

    return sorted(ips, key=rank)


def make_cert(folder: Path, ips: list[str]) -> tuple[Path, Path]:
    """Cria (ou recria) cert.pem e key.pem validos para localhost e para os IPs informados."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    folder.mkdir(parents=True, exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "professor-de-ingles")])
    names: list[x509.GeneralName] = [x509.DNSName("localhost")]
    for ip in ["127.0.0.1", *ips]:
        names.append(x509.IPAddress(ipaddress.ip_address(ip)))
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = folder / "cert.pem", folder / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return cert_path, key_path
