# PDF Expert

A free, open-source web toolkit for everyday PDF tasks — built with Django and
PyMuPDF.  All processing happens in memory on the server; nothing is written to
disk and no files are retained after the response is sent.

![Python](https://img.shields.io/badge/Python-3.12-blue)
![Django](https://img.shields.io/badge/Django-6.0.5-green)
![License](https://img.shields.io/badge/license-MIT-purple)

![PDF Expert screenshot](screenshot.png)

---

## Features

| Tool | Description |
|---|---|
| **Merge PDF** | Combine multiple PDFs into one. Drag to reorder files, preview page thumbnails per file, and set a custom output filename. |
| **Split PDF** | Extract every page individually, or define custom page ranges (e.g. `1-3, 5, 7-9`). Output is delivered as a ZIP archive. |
| **Compress PDF** | Reduce file size via PDF structure cleanup and optional JPEG image re-encoding at four quality levels. |
| **Watermark PDF** | Stamp custom text on every page. Choose from a 3 × 3 position grid, horizontal or diagonal orientation, and adjustable opacity. |

All tools display key PDF metadata (page count, file size, author, creation date)
immediately after a file is selected.

---

## Getting Started

### Requirements

- Python 3.12 or later

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/your-username/pdf-expert.git
cd pdf-expert

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Apply database migrations
python manage.py migrate

# 5. Start the development server
python manage.py runserver
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `DJANGO_SECRET_KEY` | insecure placeholder | Set to a long random string in production |
| `DJANGO_DEBUG` | `true` | Set to `false` in production |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Comma-separated list of allowed hostnames |

Copy `.env.example` to `.env` and fill in values before deploying.

---

## Usage

### Merge PDF
1. Go to **Merge PDF** in the navigation bar.
2. Drop two or more PDF files onto the upload zone, or click to browse.
3. Use the **▲ ▼** chevrons to reorder files.  Click **Preview** to inspect
   page thumbnails for any file before committing.
4. Set an output filename if desired, then click **Merge PDFs**.  The merged
   file downloads immediately.

### Split PDF
1. Go to **Split PDF** in the navigation bar.
2. Upload a single PDF file.
3. Choose a split mode:
   - **All pages** — each page becomes its own PDF.
   - **Custom ranges** — enter ranges like `1-3, 5, 7-9`.  Each range becomes
     one PDF in the output ZIP.
4. Set an output filename if desired, then click **Split PDF**.

### Compress PDF
1. Go to **Compress** in the navigation bar.
2. Upload a PDF file.
3. Select a compression level:
   - **Lossless** — PDF structure cleanup only; images are untouched.
   - **High quality** — images re-encoded at 85 % JPEG quality.
   - **Balanced** — images re-encoded at 65 % JPEG quality.
   - **Maximum** — images re-encoded at 40 % JPEG quality; smallest output.
4. Set an output filename if desired, then click **Compress PDF**.

   > The tool always returns whichever is smaller — the compressed result or
   > the original — so it is safe to use on already-optimised files.

### Watermark PDF
1. Go to **Watermark** in the navigation bar.
2. Upload a PDF file.
3. Enter your watermark text (default: `CONFIDENTIAL`).
4. Pick a position from the 3 × 3 grid and choose **Horizontal** or
   **Diagonal** orientation.
5. Adjust the opacity slider (5 %–80 %).
6. Set an output filename if desired, then click **Apply Watermark**.

---

## Project Structure

```
pdf_expert/               Django project package
├── settings.py           Application settings (env-variable driven)
├── urls.py               Root URL configuration
└── wsgi.py / asgi.py     WSGI / ASGI entry points

merger/                   Main application
├── views.py              All request handlers (fully documented)
├── models.py             Legacy models (retained for migration history)
├── urls.py               Application URL patterns
└── templates/
    └── merger/
        ├── base.html         Shared layout, CSS variables, JS helpers
        ├── home.html         Tool-picker homepage
        ├── merge.html        Merge tool (drag-and-drop, preview, FLIP reorder)
        ├── split.html        Split tool
        ├── compress.html     Compress tool
        └── watermark.html    Watermark tool

media/                    Runtime upload directory (git-ignored)
requirements.txt          Python dependencies
```

---

## Tech Stack

| Library | Version | Purpose |
|---|---|---|
| [Django](https://www.djangoproject.com/) | 6.0.5 | Web framework |
| [PyMuPDF](https://pymupdf.readthedocs.io/) | 1.27 | Page rendering, watermarking, compression |
| [PyPDF2](https://pypdf2.readthedocs.io/) | 3.0.1 | PDF merging and splitting |
| [Pillow](https://python-pillow.org/) | 12.2 | JPEG image re-encoding for compression |

No frontend framework is used — all UI is written in vanilla HTML, CSS, and
JavaScript.

---

## Architecture Notes

- **Ephemeral by design** — every view reads uploaded files into `io.BytesIO`,
  processes them, and writes the result directly to the HTTP response.  No
  temporary files are created and no data persists after the request completes.
- **AJAX endpoints** — `/preview/` and `/info/` are POST-only JSON endpoints
  consumed by the merge page to render page thumbnails and metadata badges
  without a full page reload.
- **FLIP animations** — the merge page uses the FLIP technique
  (record → update → invert → play) to animate file reordering with a smooth
  `translateY` transition, avoiding any layout thrash.

---

## Contributing

1. Fork the repository and create a feature branch.
2. Run `python manage.py check` to verify there are no configuration issues.
3. Submit a pull request with a clear description of the change.

---

## License

MIT — see [LICENSE](LICENSE) for details.
