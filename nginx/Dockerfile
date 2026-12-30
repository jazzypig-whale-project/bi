# nginx-certbot with the Spaceship DNS-01 plugin — issue/renewal of the bi.apple-certificate.solutions cert.
# The base image (nginx + certbot + auto-renewal) does not ship the Spaceship plugin — we add it via pip.
# Debian base (NOT -alpine): no wheels for musl, building from source takes longer and breaks.
ARG NGINX_CERTBOT_BASE_TAG=6.2.0-nginx1.31.9
FROM jonasal/nginx-certbot:${NGINX_CERTBOT_BASE_TAG}

# The plugin version is PINNED: a small third-party project, "latest" = "who knows what arrives".
ARG CERTBOT_DNS_SPACESHIP_VERSION=1.0.4
RUN pip install --no-cache-dir --break-system-packages \
      certbot-dns-spaceship==${CERTBOT_DNS_SPACESHIP_VERSION}
