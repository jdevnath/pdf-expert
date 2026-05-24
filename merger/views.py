"""
PDF Expert — view layer.

All operations are ephemeral: files are processed in memory (io.BytesIO) and
streamed directly to the browser as attachment downloads.  Nothing is written
to disk and no database records are created during normal use.

Endpoints
---------
GET  /              home        — tool-picker homepage
GET/POST /merge/    merge       — combine multiple PDFs into one
GET/POST /split/    split       — extract pages / page-ranges into a ZIP
GET/POST /compress/ compress    — reduce file size via stream deflation and
                                  optional JPEG image re-encoding
GET/POST /watermark/ watermark  — stamp custom text on every page
POST     /preview/  preview     — return base-64 page thumbnails (AJAX)
POST     /info/     info        — return basic PDF metadata (AJAX)
"""

import base64
import io
import re
import zipfile
from datetime import datetime

import fitz  # PyMuPDF
from django.http import FileResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST
from PIL import Image
from PyPDF2 import PdfMerger, PdfReader, PdfWriter


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _safe_filename(name: str, fallback: str) -> str:
    """Sanitise a user-supplied output filename.

    Strips path separators to prevent directory traversal, enforces a maximum
    length of 200 characters, and appends the correct extension from *fallback*
    if the supplied name is missing one.

    Args:
        name:     Raw filename from POST data.
        fallback: Default filename (e.g. ``"merged.pdf"``).

    Returns:
        A safe filename string.
    """
    name = name.strip()
    name = re.sub(r'[/\\]', '', name)
    if not name:
        return fallback
    if not name.lower().endswith(".pdf") and not name.lower().endswith(".zip"):
        name += "." + fallback.rsplit(".", 1)[-1]
    return name[:200]


def _recompress_images(doc: fitz.Document, quality: int) -> None:
    """Re-encode raster images inside *doc* at the given JPEG *quality*.

    Each image xref is processed at most once (deduplication via *seen* set).
    An image is only replaced when the re-encoded JPEG is actually smaller than
    the original, so this function never inflates a file.

    Supported source formats: JPEG, PNG, BMP.  Images in other formats, or
    images that cannot be decoded, are silently skipped.

    Args:
        doc:     Open PyMuPDF document (mutated in place).
        quality: JPEG quality level, 1–95.  Lower values = smaller files.
    """
    seen: set[int] = set()
    for page in doc:
        for img_info in page.get_images(full=True):
            xref = img_info[0]
            if xref in seen:
                continue
            seen.add(xref)
            try:
                base_img = doc.extract_image(xref)
                if base_img["ext"] not in ("jpeg", "jpg", "png", "bmp"):
                    continue
                original_bytes = base_img["image"]
                pil = Image.open(io.BytesIO(original_bytes))
                if pil.mode not in ("RGB", "L"):
                    pil = pil.convert("RGB")
                buf = io.BytesIO()
                pil.save(buf, format="JPEG", quality=quality, optimize=True)
                new_bytes = buf.getvalue()
                if len(new_bytes) < len(original_bytes):
                    doc.update_stream(xref, new_bytes)
            except Exception:
                # Silently skip unreadable or unsupported image streams.
                pass


def _parse_ranges(ranges_str: str, page_count: int) -> list[tuple[int, int]]:
    """Parse a human-readable page-range string into 0-indexed (start, end) tuples.

    Accepts comma-separated entries such as ``"1-3, 5, 7-9"``.  Page numbers
    are clamped to the valid range ``[1, page_count]`` and invalid/empty entries
    are ignored.

    Args:
        ranges_str:  Raw range string from the form (1-indexed, human-readable).
        page_count:  Total number of pages in the source PDF.

    Returns:
        List of ``(start, end)`` tuples, both 0-indexed and inclusive.
    """
    groups: list[tuple[int, int]] = []
    for part in ranges_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            start, end = int(a.strip()), int(b.strip())
        else:
            start = end = int(part)
        start = max(1, start)
        end = min(page_count, end)
        if start <= end:
            groups.append((start - 1, end - 1))
    return groups


def _wm_anchor(
    position: str, w: float, h: float, text_width: float, fontsize: float
) -> tuple[float, float]:
    """Calculate the baseline-left origin point for a watermark text block.

    The *position* string is formatted as ``"<col>-<row>"`` where *col* is one
    of ``left | center | right`` and *row* is one of ``top | middle | bottom``.
    A 6 % margin is applied on all sides.

    Args:
        position:   Position key, e.g. ``"center-middle"``.
        w:          Page width in PDF user units.
        h:          Page height in PDF user units.
        text_width: Rendered width of the watermark string in user units.
        fontsize:   Font size in points.

    Returns:
        ``(x, y)`` baseline-left origin suitable for PyMuPDF ``TextWriter.append``.
    """
    mx, my = w * 0.06, h * 0.06
    col, row = position.split("-")

    if col == "left":
        x = mx
    elif col == "center":
        x = (w - text_width) / 2
    else:  # right
        x = w - mx - text_width

    if row == "top":
        y = my + fontsize
    elif row == "middle":
        y = h / 2 + fontsize / 3
    else:  # bottom
        y = h - my

    return x, y


def _parse_pdf_date(raw: str) -> str:
    """Convert a PDF date string (``D:YYYYMMDDHHmmSS…``) to a readable label.

    Returns an empty string if *raw* is absent or cannot be parsed.
    """
    if not raw:
        return ""
    raw = raw.strip().lstrip("D:").split("+")[0].split("-")[0].split("Z")[0]
    try:
        return datetime.strptime(raw[:8], "%Y%m%d").strftime("%b %d, %Y")
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Compression level map  (level key → JPEG quality, None = no recompression)
# ---------------------------------------------------------------------------

_COMPRESS_LEVELS: dict[str, int | None] = {
    "lossless": None,  # PDF structure cleanup only; images untouched
    "high":     85,    # Minimal quality loss; good for archival copies
    "medium":   65,    # Balanced; recommended for general use
    "maximum":  40,    # Aggressive; suitable for drafts or previews
}


# ---------------------------------------------------------------------------
# Views
# ---------------------------------------------------------------------------

def home(request):
    """Render the tool-picker homepage."""
    return render(request, "merger/home.html")


def merge(request):
    """Merge two or more uploaded PDFs into a single document.

    GET  — render the merge form.
    POST — accept ``pdfs`` (multiple files) and an optional ``filename``;
           return the merged PDF as an inline download without saving to disk.
    """
    if request.method == "POST":
        files = request.FILES.getlist("pdfs")
        if len(files) < 2:
            return HttpResponseBadRequest("Please upload at least 2 PDF files.")

        filename = _safe_filename(request.POST.get("filename", ""), "merged.pdf")

        merger = PdfMerger()
        for f in files:
            merger.append(io.BytesIO(f.read()))

        output = io.BytesIO()
        merger.write(output)
        merger.close()
        output.seek(0)

        return FileResponse(
            output,
            as_attachment=True,
            filename=filename,
            content_type="application/pdf",
        )

    return render(request, "merger/merge.html")


def split(request):
    """Split a PDF into individual pages or custom page-range groups.

    GET  — render the split form.
    POST — accept a single ``pdf`` file, a ``split_mode`` (``"all"`` or
           ``"ranges"``), an optional ``ranges`` string, and an optional
           ``filename``; return a ZIP archive of the resulting PDFs.
    """
    if request.method == "POST":
        f = request.FILES.get("pdf")
        if not f:
            return HttpResponseBadRequest("Please upload a PDF file.")

        data = f.read()
        reader = PdfReader(io.BytesIO(data))
        page_count = len(reader.pages)

        split_mode = request.POST.get("split_mode", "all")
        ranges_str = request.POST.get("ranges", "").strip()

        if split_mode == "ranges" and ranges_str:
            groups = _parse_ranges(ranges_str, page_count)
            if not groups:
                return HttpResponseBadRequest("No valid page ranges provided.")
        else:
            groups = [(i, i) for i in range(page_count)]

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for start, end in groups:
                writer = PdfWriter()
                for page_num in range(start, end + 1):
                    writer.add_page(reader.pages[page_num])
                page_buf = io.BytesIO()
                writer.write(page_buf)
                name = (
                    f"pages_{start+1}-{end+1}.pdf"
                    if start != end
                    else f"page_{start+1}.pdf"
                )
                zf.writestr(name, page_buf.getvalue())

        zip_buf.seek(0)
        filename = _safe_filename(request.POST.get("filename", ""), "split_pages.zip")
        return FileResponse(
            zip_buf,
            as_attachment=True,
            filename=filename,
            content_type="application/zip",
        )

    return render(request, "merger/split.html")


def compress(request):
    """Reduce the file size of a PDF.

    GET  — render the compress form.
    POST — accept a ``pdf`` file, a ``level`` key (see ``_COMPRESS_LEVELS``),
           and an optional ``filename``.

    The output is always the smaller of the processed result and the original
    upload, so this endpoint never returns a file larger than the input.

    Compression strategy by level:

    - ``lossless`` — PDF structure cleanup (garbage collection + deflate) with
      no image recompression.
    - ``high``     — Images re-encoded at JPEG quality 85.
    - ``medium``   — Images re-encoded at JPEG quality 65.
    - ``maximum``  — Images re-encoded at JPEG quality 40.
    """
    if request.method == "POST":
        f = request.FILES.get("pdf")
        if not f:
            return HttpResponseBadRequest("Please upload a PDF file.")

        level = request.POST.get("level", "lossless")
        if level not in _COMPRESS_LEVELS:
            level = "lossless"
        filename = _safe_filename(request.POST.get("filename", ""), "compressed.pdf")

        data = f.read()
        doc = fitz.open(stream=data, filetype="pdf")

        quality = _COMPRESS_LEVELS[level]
        if quality is not None:
            _recompress_images(doc, quality)

        out_bytes = doc.tobytes(garbage=4, deflate=True, clean=True)
        doc.close()

        # Never return a file larger than the original.
        if len(out_bytes) >= len(data):
            out_bytes = data

        return FileResponse(
            io.BytesIO(out_bytes),
            as_attachment=True,
            filename=filename,
            content_type="application/pdf",
        )

    return render(request, "merger/compress.html")


def watermark(request):
    """Stamp custom text on every page of a PDF.

    GET  — render the watermark form (passes ``positions`` list to template).
    POST — accept a ``pdf`` file and the following parameters:

    - ``text``     — watermark string (default: ``"CONFIDENTIAL"``).
    - ``opacity``  — float 0.05–1.0 (default: ``0.25``).
    - ``position`` — one of nine grid keys, e.g. ``"center-middle"``.
    - ``rotation`` — ``"horizontal"`` (default) or ``"diagonal"`` (45 °).
    - ``filename`` — optional output filename.

    Font size is scaled to the page width and clamped to [20, 64] pt so that
    the watermark is legible on both A4 and US-Letter pages.
    """
    if request.method == "POST":
        f = request.FILES.get("pdf")
        if not f:
            return HttpResponseBadRequest("Please upload a PDF file.")

        text = request.POST.get("text", "CONFIDENTIAL").strip() or "CONFIDENTIAL"
        try:
            opacity = float(request.POST.get("opacity", "0.25"))
        except ValueError:
            opacity = 0.25
        opacity = max(0.05, min(1.0, opacity))

        position = request.POST.get("position", "center-middle")
        valid_positions = {
            "left-top", "center-top", "right-top",
            "left-middle", "center-middle", "right-middle",
            "left-bottom", "center-bottom", "right-bottom",
        }
        if position not in valid_positions:
            position = "center-middle"

        diagonal = request.POST.get("rotation", "horizontal") == "diagonal"

        data = f.read()
        doc = fitz.open(stream=data, filetype="pdf")
        font = fitz.Font("helv")

        for page in doc:
            w, h = page.rect.width, page.rect.height
            fontsize = max(20, min(64, w / max(len(text), 1) * 1.1))
            text_width = font.text_length(text, fontsize=fontsize)
            x, y = _wm_anchor(position, w, h, text_width, fontsize)

            tw = fitz.TextWriter(page.rect, opacity=opacity, color=(0.55, 0.55, 0.55))
            tw.append((x, y), text, font=font, fontsize=fontsize)

            if diagonal:
                # Rotate 45 ° clockwise around the text's own centre point.
                pivot = fitz.Point(x + text_width / 2, y - fontsize / 2)
                tw.write_text(page, morph=(pivot, fitz.Matrix(45)))
            else:
                tw.write_text(page)

        out_bytes = doc.tobytes()
        doc.close()

        filename = _safe_filename(request.POST.get("filename", ""), "watermarked.pdf")
        return FileResponse(
            io.BytesIO(out_bytes),
            as_attachment=True,
            filename=filename,
            content_type="application/pdf",
        )

    # Position grid data passed to template for rendering the 3 × 3 picker.
    positions = [
        ("left-top",      "Top left"),
        ("center-top",    "Top center"),
        ("right-top",     "Top right"),
        ("left-middle",   "Middle left"),
        ("center-middle", "Center"),
        ("right-middle",  "Middle right"),
        ("left-bottom",   "Bottom left"),
        ("center-bottom", "Bottom center"),
        ("right-bottom",  "Bottom right"),
    ]
    return render(request, "merger/watermark.html", {"positions": positions})


@require_POST
def preview(request):
    """Return base-64 PNG thumbnails for up to 12 pages of a PDF (AJAX).

    Accepts a single ``pdf`` file via multipart POST.  Each page is rendered
    at 22 % of its native resolution, which produces thumbnails of roughly
    120 × 170 px for A4 pages — sufficient for visual verification without
    excessive payload size.

    Response JSON schema::

        {
          "page_count": <int>,
          "thumbnails": [
            {"page": <int>, "data": "data:image/png;base64,…"},
            …
          ]
        }
    """
    f = request.FILES.get("pdf")
    if not f:
        return JsonResponse({"error": "No file provided"}, status=400)

    data = f.read()
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        return JsonResponse({"error": "Invalid PDF"}, status=400)

    page_count = len(doc)
    thumbnails = []
    limit = min(page_count, 12)

    for i in range(limit):
        page = doc[i]
        pix = page.get_pixmap(matrix=fitz.Matrix(0.22, 0.22))
        img_bytes = pix.tobytes("png")
        b64 = base64.b64encode(img_bytes).decode()
        thumbnails.append({"page": i + 1, "data": f"data:image/png;base64,{b64}"})

    doc.close()
    return JsonResponse({"page_count": page_count, "thumbnails": thumbnails})


@require_POST
def info(request):
    """Return basic metadata for a PDF (AJAX).

    Accepts a single ``pdf`` file via multipart POST and reads document
    metadata without rendering any pages, making it fast even for large files.

    Response JSON schema::

        {
          "page_count": <int>,
          "word_count":  <int>,
          "title":       <str>,
          "author":      <str>,
          "created":     <str>,   // e.g. "Mar 05, 2026" or ""
          "modified":    <str>
        }
    """
    f = request.FILES.get("pdf")
    if not f:
        return JsonResponse({"error": "No file provided"}, status=400)
    data = f.read()
    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception:
        return JsonResponse({"error": "Invalid PDF"}, status=400)

    meta = doc.metadata or {}
    page_count = len(doc)

    word_count = sum(len(page.get_text().split()) for page in doc)

    doc.close()
    return JsonResponse({
        "page_count": page_count,
        "word_count":  word_count,
        "title":       (meta.get("title")  or "").strip(),
        "author":      (meta.get("author") or "").strip(),
        "created":     _parse_pdf_date(meta.get("creationDate", "")),
        "modified":    _parse_pdf_date(meta.get("modDate", "")),
    })
