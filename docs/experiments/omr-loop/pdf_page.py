"""One PDF page → PNG at 300 dpi (pdf-worker's venv: it has PyMuPDF).

    pdf_page.py FILE.pdf PAGE OUT.png      # PAGE counts from 1
"""
import sys

import fitz

pdf, number, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
fitz.open(pdf)[number - 1].get_pixmap(dpi=300).save(out)
