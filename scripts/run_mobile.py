"""Inicia o sistema em HTTPS para usar a camera de um celular Android.

Uso (com o ambiente ativado):   python scripts/run_mobile.py
Opcional:  python scripts/run_mobile.py --ip 192.168.137.1   (força o IP mostrado no QR code)

O notebook e o celular precisam estar na mesma rede (por exemplo, o hotspot do Windows).
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import mobile  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip", help="IP do notebook a usar no endereço e no QR code")
    ap.add_argument("--local-ai", action="store_true", help="o QR code abre a versão com YOLO e SLM dentro do celular (/mobile)")
    ap.add_argument("--port", type=int, default=int(os.getenv("PORT", "8443")))
    args = ap.parse_args()

    ips = mobile.lan_ips()
    if args.ip:
        ips = [args.ip] + [i for i in ips if i != args.ip]
    if not ips:
        print("Não achei o IP do notebook na rede. Ligue o hotspot (ou conecte ao Wi-Fi) e rode de novo,")
        print("ou informe o IP: python scripts/run_mobile.py --ip 192.168.137.1")
        return 1

    cert, key = mobile.make_cert(ROOT / "certs", ips)
    urls = [f"https://{ip}:{args.port}" for ip in ips]

    print("\nNo celular, conectado à mesma rede, abra:")
    for u in urls:
        print("   ", u, "   (notebook processa)")
        print("   ", u + "/mobile", "   (celular processa: YOLO e SLM dentro do aparelho)")
    print("\nO Chrome vai avisar que a conexão não é particular (o certificado é do próprio notebook).")
    print("Toque em Avançado e depois em Continuar. Em seguida, permita o uso da câmera.\n")
    try:
        import qrcode

        qr = qrcode.QRCode(border=1)
        target = urls[0] + ("/mobile" if args.local_ai else "")
        qr.add_data(target)
        qr.make()
        qr.print_ascii(invert=True)
        print(f"\nQR code para {target}\n")
    except Exception as exc:  # noqa: BLE001
        print(f"(QR code indisponível: {exc.__class__.__name__}. Digite o endereço no celular.)")

    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=args.port, ssl_keyfile=str(key), ssl_certfile=str(cert), log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
