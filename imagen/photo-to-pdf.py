#!/usr/bin/env python3
"""
photo-to-pdf.py — Convierte una carpeta de fotos en un PDF para Kindle 4 (D01100)

Convierte las fotos a escala de grises (16 niveles), E-Ink. 
Las ajusta a 600x800 px (letterbox o recorte), 
y finalmente las guarda en un PDF.

Uso:
    python photo-to-pdf.py

Comportamiento:
  1. Si junto al script existe una carpeta llamada "album" -> la procesa.
     El PDF queda junto al script.
  2. Si no existe, pregunta:
        [1] procesar la carpeta donde está el script (por defecto)
        [2] indicar la ruta de otra carpeta (el PDF queda un nivel arriba,
            o en la carpeta que elijas)

Requisitos:
    pip install Pillow img2pdf
    pip install pillow-heif      (opcional, solo si tienes fotos .heic)
"""

import sys
import shutil
import tempfile
from pathlib import Path

try:
    from PIL import Image, ImageOps
    import img2pdf
except ImportError:
    print("Faltan dependencias. Ejecuta:\n    pip install Pillow img2pdf")
    input("\nEnter para salir...")
    sys.exit(1)

# HEIC opcional (fotos de iPhone)
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass

# ----------------------------- Configuración -----------------------------
SCREEN_W, SCREEN_H = 600, 800      # Resolución del Kindle 4
ALBUM_FOLDER_NAME = "album"        # Carpeta que se busca automáticamente
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
JPEG_QUALITY = 90
BACKGROUND = 255                   # 255 = barras blancas, 0 = negras (letterbox)
MAX_CROP_LOSS = 0.30               # Si recortar perdería más de 30% de la foto,
                                   # se usa letterbox (foto completa con barras)
FOCUS_Y = 0.40                     # Punto vertical del recorte (0.5 = centro;
                                   # 0.4 favorece la parte alta: caras, cielo)
SUFFIX = "_kindle"
# -------------------------------------------------------------------------


def list_images(folder: Path):
    """Imágenes de la carpeta (sin subcarpetas), en orden natural por nombre."""
    imgs = [p for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in EXTENSIONS and not p.name.startswith(".")]
    return sorted(imgs, key=lambda p: p.name.lower())


def ask(prompt: str, default: str = "") -> str:
    ans = input(prompt).strip().strip('"').strip("'")
    return ans or default


def ask_folder(prompt: str) -> Path:
    """Pide una carpeta válida (acepta arrastrar y soltar, comillas y ~)."""
    while True:
        raw = ask(prompt)
        if not raw:
            continue
        p = Path(raw).expanduser()
        if p.is_dir():
            return p.resolve()
        print("  Esa carpeta no existe, intenta de nuevo.")


def find_album_folder(base: Path):
    """Busca 'album' junto al script, sin distinguir mayúsculas."""
    for p in base.iterdir():
        if p.is_dir() and p.name.lower() == ALBUM_FOLDER_NAME:
            return p
    return None


def choose_source_and_output(base: Path):
    """Decide qué carpeta procesar y dónde dejar el PDF."""
    album = find_album_folder(base)
    if album:
        print(f"Carpeta '{album.name}' encontrada.")
        return album, base

    print(f"No encontré una carpeta llamada '{ALBUM_FOLDER_NAME}' junto al script.\n")
    here_count = len(list_images(base))

    if here_count:
        print(f"  [1] Procesar esta carpeta ({here_count} imágenes)   <- Enter")
        print("  [2] Indicar la ruta de otra carpeta")
        choice = ask("\nOpción: ", "1")
    else:
        print("Tampoco hay imágenes en la carpeta del script.")
        choice = "2"

    if choice == "1":
        return base, base

    src = ask_folder("\nRuta de la carpeta con las fotos (puedes arrastrarla aquí): ")
    default_out = src.parent
    print(f"\nEl PDF se guardará en: {default_out}")
    other = ask("Enter para aceptar, o escribe otra carpeta: ")
    if other:
        out = Path(other).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        return src, out.resolve()
    return src, default_out


def prepare(img: Image.Image) -> Image.Image:
    """Orienta, pasa a grises, mejora contraste y ajusta a 600x800."""
    img = ImageOps.exif_transpose(img)          # respeta la rotación de la cámara
    img = img.convert("L")
    img = ImageOps.autocontrast(img, cutoff=1)  # E-Ink agradece contraste extra

    w, h = img.size
    target_ratio = SCREEN_W / SCREEN_H
    ratio = w / h

    # Fracción de la foto que se perdería al recortar para llenar la pantalla
    crop_loss = 1 - (ratio / target_ratio if ratio < target_ratio else target_ratio / ratio)

    if crop_loss <= MAX_CROP_LOSS:
        # Llena toda la pantalla, sin bordes
        return ImageOps.fit(img, (SCREEN_W, SCREEN_H), Image.LANCZOS, centering=(0.5, FOCUS_Y))

    # Foto muy distinta (p. ej. panorámica): se muestra completa con barras
    fitted = ImageOps.contain(img, (SCREEN_W, SCREEN_H), Image.LANCZOS)
    canvas = Image.new("L", (SCREEN_W, SCREEN_H), BACKGROUND)
    canvas.paste(fitted, ((SCREEN_W - fitted.width) // 2, (SCREEN_H - fitted.height) // 2))
    return canvas


def main():
    base = Path(__file__).resolve().parent
    print("=== Álbum para Kindle 4 (600x800, grises) ===\n")

    src, out_dir = choose_source_and_output(base)
    images = list_images(src)
    if not images:
        print(f"\nNo hay imágenes en: {src}")
        input("\nEnter para salir...")
        return

    name = src.name if src.name.lower() != ALBUM_FOLDER_NAME else "album"
    pdf_path = out_dir / f"{name}{SUFFIX}.pdf"

    print(f"\nCarpeta : {src}")
    print(f"Imágenes: {len(images)}")
    print(f"Salida  : {pdf_path}\n")

    tmp = Path(tempfile.mkdtemp(prefix="kindle_album_"))
    pages, failed = [], []
    try:
        for i, path in enumerate(images, 1):
            print(f"  [{i}/{len(images)}] {path.name}", end="\r")
            try:
                with Image.open(path) as im:
                    out = prepare(im)
                dest = tmp / f"{i:05d}.jpg"
                out.save(dest, "JPEG", quality=JPEG_QUALITY, dpi=(167, 167))
                pages.append(str(dest))
            except Exception as e:
                failed.append((path.name, e))

        if not pages:
            print("\nNinguna imagen se pudo procesar.")
        else:
            with open(pdf_path, "wb") as f:
                f.write(img2pdf.convert(pages))
            size_mb = pdf_path.stat().st_size / 1_048_576
            print(f"\n\nListo: {len(pages)} páginas, {size_mb:.1f} MB")
            print(f"PDF: {pdf_path}")
            print("\nCópialo a la carpeta 'documents' del Kindle por USB.")

        for fname, err in failed:
            print(f"  Omitida: {fname} ({err})")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    input("\nEnter para salir...")


if __name__ == "__main__":
    main()
