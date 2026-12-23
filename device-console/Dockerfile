ARG BUILD_FROM
FROM ${BUILD_FROM}

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/device-console \
    DEVICE_CONSOLE_PEER_GUARD=1 \
    DEVICE_CONSOLE_DATA=/data \
    INGRESS_PORT=8099

COPY requirements.txt /tmp/requirements.txt
RUN apk add --no-cache --virtual .build-deps build-base libffi-dev openssl-dev cargo \
    && pip3 install --no-cache-dir --prefer-binary -r /tmp/requirements.txt \
    && apk del .build-deps \
    && rm /tmp/requirements.txt

COPY rootfs /
COPY app /opt/device-console
RUN chmod a+x /etc/s6-overlay/s6-rc.d/device-console/run /etc/s6-overlay/s6-rc.d/device-console/finish

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8099/health', timeout=4)" || exit 1
