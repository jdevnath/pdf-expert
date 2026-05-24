"""URL configuration for the ``merger`` application.

All routes are mounted at the site root by ``pdf_expert/urls.py``.

Route summary
-------------
/               home        Tool-picker homepage
/merge/         merge       PDF merge tool (GET: form, POST: download)
/split/         split       PDF split tool (GET: form, POST: download)
/compress/      compress    PDF compression tool (GET: form, POST: download)
/watermark/     watermark   PDF watermark tool (GET: form, POST: download)
/preview/       preview     Page-thumbnail AJAX endpoint (POST only)
/info/          info        PDF metadata AJAX endpoint (POST only)
"""

from django.urls import path
from . import views

urlpatterns = [
    # ── Pages ────────────────────────────────────────────────────────────
    path("", views.home, name="home"),
    path("merge/", views.merge, name="merge"),
    path("split/", views.split, name="split"),
    path("compress/", views.compress, name="compress"),
    path("watermark/", views.watermark, name="watermark"),

    # ── AJAX / JSON endpoints ─────────────────────────────────────────────
    path("preview/", views.preview, name="preview"),
    path("info/", views.info, name="info"),
]
