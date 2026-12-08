"""Bounded upload policy shared by the PDF endpoint and HTTP middleware."""
MAX_PDF_MIB = 32
MAX_PDF = MAX_PDF_MIB * 1024 * 1024
MAX_PDF_REQUEST = MAX_PDF + 1024 * 1024  # multipart overhead only
