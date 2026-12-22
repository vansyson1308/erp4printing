# Prentiq — application image.
#
# The image is built from THIS repository plus the open-source ERP runtime
# fetched at the exact commit pinned in runtime.lock. The runtime is a
# build-time dependency and is never committed to this repository
# (see THIRD_PARTY_NOTICES.md).
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DEBIAN_FRONTEND=noninteractive

# wkhtmltopdf must be the patched-Qt build from wkhtmltopdf/packaging:
# Debian's own package is unpatched and silently drops the report
# header/footer (blank company block on every customer document).
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        libxml2-dev libxslt1-dev \
        libldap2-dev libsasl2-dev \
        libjpeg-dev zlib1g-dev \
        fonts-dejavu-core fonts-freefont-ttf \
        postgresql-client \
        curl fontconfig libjpeg62-turbo libxrender1 xfonts-75dpi xfonts-base \
    && curl -fsSL -o /tmp/wkhtmltox.deb \
        https://github.com/wkhtmltopdf/packaging/releases/download/0.12.6.1-3/wkhtmltox_0.12.6.1-3.bookworm_amd64.deb \
    && apt-get install -y --no-install-recommends /tmp/wkhtmltox.deb \
    && rm /tmp/wkhtmltox.deb \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/prentiq

# Fetch the pinned runtime commit (runtime.lock is the single source of
# truth; changing it invalidates this layer and everything below).
COPY runtime.lock ./
RUN sha="$(grep '^runtime_commit_sha=' runtime.lock | cut -d= -f2 | tr -d ' \r')" \
    && echo "Fetching pinned runtime commit ${sha}" \
    && curl -fL --retry 3 -o /tmp/runtime.tar.gz \
        "https://github.com/odoo/odoo/archive/${sha}.tar.gz" \
    && mkdir /tmp/runtime \
    && tar -xzf /tmp/runtime.tar.gz -C /tmp/runtime --strip-components=1 \
    && mv /tmp/runtime/odoo /tmp/runtime/addons /tmp/runtime/odoo-bin \
         /tmp/runtime/requirements.txt ./ \
    && rm -rf /tmp/runtime /tmp/runtime.tar.gz

# rl-renderPM draws barcodes; the runtime lists it for Windows only because
# Debian ships it inside its reportlab package.
RUN pip install -r requirements.txt && pip install libsass lxml_html_clean rl-renderPM==4.0.3

# Prentiq product layer.
COPY custom_addons ./custom_addons
COPY scripts ./scripts
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh \
    && useradd --create-home --home-dir /var/lib/odoo odoo \
    && mkdir -p /var/lib/odoo && chown -R odoo:odoo /var/lib/odoo /opt/prentiq

USER odoo
EXPOSE 8069
ENTRYPOINT ["/entrypoint.sh"]
CMD ["server"]
