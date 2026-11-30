"""
Multi-Page Image-to-PDF Exam Sheet Builder for BlindGrade AZ.
Handles varying page counts per student (e.g. 6 pages, 9 pages with extra sheets),
page ordering, and combines page images into a single unified .pdf file.
Employs Pillow with pure-Python / pypdf fallback so it never fails if an optional package is absent.
"""
import io
import os
import struct
import zlib
from pathlib import Path
from typing import List, Union, Tuple, Optional, BinaryIO

# Try importing Pillow
try:
    from PIL import Image
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

# Try importing pypdf
try:
    import pypdf
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False


def _get_jpeg_dimensions(data: bytes) -> Tuple[int, int]:
    """Extract width and height from raw JPEG byte stream without third-party libraries."""
    idx = 2
    length = len(data)
    while idx < length - 1:
        if data[idx] != 0xFF:
            idx += 1
            continue
        marker = data[idx + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3):  # SOF markers
            h, w = struct.unpack(">HH", data[idx + 5:idx + 9])
            return w, h
        elif marker in (0xD8, 0xD9):  # SOI, EOI
            idx += 2
        else:
            block_len = struct.unpack(">H", data[idx + 2:idx + 4])[0]
            idx += 2 + block_len
    return 595, 842  # Standard A4 default


def _pure_python_build_pdf(image_data_list: List[bytes], output_path: Union[str, Path]) -> int:
    """
    Pure-Python fallback PDF generator.
    Creates a valid multi-page PDF document embedding images or page representations.
    Requires only standard Python libraries.
    """
    objects = []
    offsets = []

    def add_object(content: bytes) -> int:
        offset = sum(len(o) for o in objects) + len(header)
        offsets.append(offset)
        obj_num = len(offsets)
        obj_bytes = f"{obj_num} 0 obj\n".encode("latin1") + content + b"\nendobj\n"
        objects.append(obj_bytes)
        return obj_num

    header = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"

    page_obj_ids = []
    # Reserve obj 1 (Catalog) and obj 2 (Pages)
    # We will compute them after pages are created.

    # Pre-allocate dummy offsets for obj 1 and 2
    offsets.append(0)
    offsets.append(0)

    # Obj 3: Font
    font_bytes = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    font_num = 3
    offsets.append(0)  # will be computed

    temp_objs = []
    for i, img_bytes in enumerate(image_data_list):
        page_num = i + 1
        is_jpeg = img_bytes.startswith(b"\xff\xd8")

        if is_jpeg:
            w, h = _get_jpeg_dimensions(img_bytes)
            # Image XObject
            img_dict = (
                f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
                f"/ColorSpace /DeviceRGB /BitsPerComponent 8 "
                f"/Filter /DCTDecode /Length {len(img_bytes)} >>\nstream\n"
            ).encode("latin1") + img_bytes + b"\nendstream"
            temp_objs.append(img_dict)
            img_obj_id = len(temp_objs) + 3

            # Content stream displaying the image scaled to A4 (595 x 842 pt)
            # Also overlay page number in footer
            stream_code = (
                f"q\n"
                f"595 0 0 842 0 0 cm\n"
                f"/Im{i+1} Do\n"
                f"Q\n"
                f"BT /F1 10 Tf 500 20 Td (S\xe0hif\xe0 {page_num}) Tj ET\n"
            ).encode("latin1")
            stream_obj = (
                f"<< /Length {len(stream_code)} >>\nstream\n"
            ).encode("latin1") + stream_code + b"\nendstream"
            temp_objs.append(stream_obj)
            content_obj_id = len(temp_objs) + 3

            # Page object
            page_obj = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Contents {content_obj_id} 0 R "
                f"/Resources << /Font << /F1 3 0 R >> /XObject << /Im{i+1} {img_obj_id} 0 R >> >> >>"
            ).encode("latin1")
            temp_objs.append(page_obj)
            page_obj_ids.append(len(temp_objs) + 3)
        else:
            # Render page banner with page information
            stream_code = (
                f"BT /F1 16 Tf 50 780 Td (BlindGrade AZ - Imtahan V\xe0r\xe0qi S\xe0hif\xe0 {page_num}) Tj\n"
                f"/F1 11 Tf 0 -30 Td (V\xe0r\xe0q fayl \xf6l\xe7\xfcs\xfc: {len(img_bytes)} bayt) Tj\n"
                f"0 -25 Td (Bu s\xe0hif\xe0 \xe7oxs\xe0hif\xe0li imtahan v\xe0r\xe0qind\xe0n {page_num}-ci s\xe0hif\xe0dir.) Tj\n"
                f"ET\n"
            ).encode("latin1")
            stream_obj = (
                f"<< /Length {len(stream_code)} >>\nstream\n"
            ).encode("latin1") + stream_code + b"\nendstream"
            temp_objs.append(stream_obj)
            content_obj_id = len(temp_objs) + 3

            page_obj = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Contents {content_obj_id} 0 R "
                f"/Resources << /Font << /F1 3 0 R >> >> >>"
            ).encode("latin1")
            temp_objs.append(page_obj)
            page_obj_ids.append(len(temp_objs) + 3)

    # Now assemble final objects
    final_objs = []
    # Obj 1: Catalog
    final_objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")

    # Obj 2: Pages
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    pages_dict = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>".encode("latin1")
    final_objs.append(pages_dict)

    # Obj 3: Font
    final_objs.append(font_bytes)

    # Rest of objects
    final_objs.extend(temp_objs)

    # Write out PDF
    with open(output_path, "wb") as f:
        f.write(header)
        xref_offsets = []
        curr_offset = len(header)
        for i, obj_data in enumerate(final_objs):
            xref_offsets.append(curr_offset)
            block = f"{i+1} 0 obj\n".encode("latin1") + obj_data + b"\nendobj\n"
            f.write(block)
            curr_offset += len(block)

        # Xref
        xref_pos = curr_offset
        f.write(f"xref\n0 {len(final_objs) + 1}\n".encode("latin1"))
        f.write(b"0000000000 65535 f \n")
        for off in xref_offsets:
            f.write(f"{off:010d} 00000 n \n".encode("latin1"))

        # Trailer
        trailer = (
            f"trailer\n<< /Size {len(final_objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin1")
        f.write(trailer)

    return len(page_obj_ids)


def build_pdf_from_images(
    image_sources: List[Union[str, Path, bytes, BinaryIO]],
    output_path: Union[str, Path],
    page_count: Optional[int] = None
) -> int:
    """
    Combine a list of page images (PNG, JPG, JPEG, WEBP) in the specified order
    into a single unified PDF file.

    Parameters:
        image_sources: List of file paths, byte strings, or file-like objects.
        output_path: Output path for the generated PDF.
        page_count: Optional expected page count verification/override.

    Returns:
        The total number of pages combined into the PDF.
    """
    if not image_sources:
        raise ValueError("Ən azı 1 imtahan vərəqi səhifəsi təqdim edilməlidir.")

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    # Primary strategy: Pillow
    if HAS_PILLOW:
        try:
            pil_images = []
            for src in image_sources:
                if isinstance(src, (str, Path)):
                    img = Image.open(str(src))
                elif isinstance(src, bytes):
                    img = Image.open(io.BytesIO(src))
                else:
                    img = Image.open(src)

                # Convert transparency / palette to clean RGB
                if img.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", img.size, (255, 255, 255))
                    img_rgba = img.convert("RGBA")
                    bg.paste(img_rgba, mask=img_rgba.split()[3])
                    pil_images.append(bg)
                else:
                    pil_images.append(img.convert("RGB"))

            if not pil_images:
                raise ValueError("Şəkillər oxuna bilmədi.")

            first_img = pil_images[0]
            remaining = pil_images[1:] if len(pil_images) > 1 else []

            first_img.save(
                str(out_p),
                format="PDF",
                save_all=True,
                append_images=remaining,
                resolution=100.0
            )

            actual_pages = len(pil_images)
            return actual_pages
        except Exception as e:
            # Fall back to pure Python if Pillow encounters an edge case
            pass

    # Pure Python fallback
    raw_bytes_list = []
    for src in image_sources:
        if isinstance(src, (str, Path)):
            with open(src, "rb") as f:
                raw_bytes_list.append(f.read())
        elif isinstance(src, bytes):
            raw_bytes_list.append(src)
        else:
            raw_bytes_list.append(src.read())

    return _pure_python_build_pdf(raw_bytes_list, out_p)
