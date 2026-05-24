"""
Database models for PDF Expert.

Note: The current architecture is fully ephemeral — all PDF processing happens
in memory and results are streamed directly to the browser.  These models are
retained for migration history and may be used in future features (e.g. job
queuing, processing history, or async background tasks).
"""

from django.db import models


class MergeJob(models.Model):
    """Records a single PDF merge operation.

    Fields:
        created_at:  Timestamp set automatically when the record is created.
        result_file: Path to the merged output PDF under ``media/merged/``.
    """

    created_at = models.DateTimeField(auto_now_add=True)
    result_file = models.FileField(upload_to="merged/", blank=True, null=True)

    def __str__(self):
        return f"MergeJob #{self.pk}"


class UploadedPDF(models.Model):
    """Represents one input file within a :class:`MergeJob`.

    Fields:
        job:   Foreign key back to the parent :class:`MergeJob`.
        file:  Uploaded PDF stored under ``media/uploads/``.
        order: Integer controlling the merge sequence (ascending).
    """

    job = models.ForeignKey(MergeJob, on_delete=models.CASCADE, related_name="pdfs")
    file = models.FileField(upload_to="uploads/")
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]


class SplitJob(models.Model):
    """Records a single PDF split operation.

    Fields:
        created_at:   Timestamp set automatically when the record is created.
        source_file:  Original uploaded PDF stored under ``media/uploads/``.
        result_file:  ZIP archive of extracted PDFs under ``media/split/``.
        page_count:   Total number of pages in the source PDF.
        output_count: Number of individual PDFs produced.
    """

    created_at = models.DateTimeField(auto_now_add=True)
    source_file = models.FileField(upload_to="uploads/")
    result_file = models.FileField(upload_to="split/", blank=True, null=True)
    page_count = models.PositiveIntegerField(default=0)
    output_count = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"SplitJob #{self.pk}"
