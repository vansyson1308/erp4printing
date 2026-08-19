# Third-Party Notices

Prentiq is a product layer. The repository contains only the Prentiq
addons, scripts, documentation and packaging; the components below are
fetched or installed at build/deploy time and are licensed by their
respective owners. Required copyright and license notices are preserved;
none of the components below are represented as Prentiq code.

## Open-source ERP runtime — Odoo Community

- Source: https://github.com/odoo/odoo
- Version: 19.0, pinned to the exact commit in [runtime.lock](runtime.lock)
- License: GNU LGPL v3
- Role: provides the application framework and commodity ERP modules
  (CRM, sales, inventory, purchasing, manufacturing execution,
  accounting/invoicing, portal). The Docker build downloads this exact
  commit; upstream code is used unmodified and is never committed to
  this repository.

## wkhtmltopdf (patched Qt build)

- Source: https://github.com/wkhtmltopdf/packaging
  (0.12.6.1-3, Debian bookworm build)
- License: LGPL v3
- Role: server-side PDF rendering for customer documents. The patched-Qt
  build is required — distribution-packaged unpatched builds silently
  drop document headers/footers.

## PostgreSQL

- Image: `postgres:16` (Docker Official Image)
- License: PostgreSQL License
- Role: database server.

## Python dependencies

- The runtime's `requirements.txt` (installed at image build), plus
  `libsass` and `lxml_html_clean` for web-asset compilation.
- Licenses: per package (BSD/MIT/LGPL and similar permissive licenses);
  see each package's metadata on PyPI.

## Base image

- `python:3.12-slim-bookworm` (Docker Official Image; Debian packages
  under their respective licenses).

## Fonts

- DejaVu and GNU FreeFont families (installed in the image) under their
  respective free licenses, used for PDF rendering including Vietnamese
  diacritics and the ₫ currency glyph.
