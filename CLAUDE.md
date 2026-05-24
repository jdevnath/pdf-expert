# CLAUDE.md

Developer reference for Claude Code when working in this repository.

## Common Commands

```bash
# Activate virtual environment
source .venv/bin/activate

# Run development server
python manage.py runserver

# Apply pending migrations
python manage.py migrate

# Generate new migrations after model changes
python manage.py makemigrations

# Open Django shell
python manage.py shell

# Verify configuration
python manage.py check
```

## Architecture

Single Django application (`merger`) mounted at `/`.

### Request Flow

| Method | Path | Handler | Description |
|---|---|---|---|
| GET | `/` | `home` | Tool-picker homepage |
| GET/POST | `/merge/` | `merge` | Merge multiple PDFs into one |
| GET/POST | `/split/` | `split` | Split a PDF into pages or ranges |
| GET/POST | `/compress/` | `compress` | Reduce file size |
| GET/POST | `/watermark/` | `watermark` | Stamp text on every page |
| POST | `/preview/` | `preview` | AJAX — page thumbnails (base-64 PNG) |
| POST | `/info/` | `info` | AJAX — document metadata JSON |

### Ephemeral Processing

All POST handlers read uploads into `io.BytesIO`, process in memory, and return a `FileResponse` with `Content-Disposition: attachment`.  No files are written to disk and no database records are created during normal operation.

### Key Helpers in `views.py`

| Helper | Purpose |
|---|---|
| `_safe_filename(name, fallback)` | Sanitise user-supplied output filenames |
| `_recompress_images(doc, quality)` | Re-encode raster images at a given JPEG quality; skips images that would grow |
| `_parse_ranges(ranges_str, page_count)` | Convert `"1-3, 5, 7-9"` into 0-indexed tuples |
| `_wm_anchor(position, w, h, …)` | Calculate text origin for 9-point position grid |
| `_parse_pdf_date(raw)` | Parse PDF `D:YYYYMMDDHHmmSS` date strings |

### Models (`merger/models.py`)

`MergeJob`, `UploadedPDF`, and `SplitJob` are retained for migration history.  They are not used by the current ephemeral architecture but may be used in future features.

### Templates

All templates extend `merger/base.html`, which provides:
- CSS custom properties (`--red`, `--gray-*`, `--radius`, etc.)
- Shared component styles (drop zone, file item, buttons, PDF info badges)
- `fetchPdfInfo(file, csrfToken)` — async helper that POSTs to `/info/`
- `buildInfoBadges(data, fileSize)` — renders metadata badge HTML

### Frontend Patterns

- **File preview (merge page)** — per-file AJAX call to `/preview/`; thumbnails cached in a `Map` keyed by `name|size` to avoid redundant fetches.
- **FLIP reorder animation** — records `getBoundingClientRect().top` for all items, swaps the array, re-renders, then animates items from their recorded positions using `transform: translateY` + CSS transition.
- **PDF info strip** — all four tool pages call `/info/` automatically when a file is selected and display page count, file size, author, and creation date.

### File Storage

SQLite (`db.sqlite3`) for the database.  `MEDIA_ROOT` is `BASE_DIR/media`; the `media/` directory is git-ignored and created at runtime.  In development, media files are served by Django via the `static()` helper in `pdf_expert/urls.py`.
