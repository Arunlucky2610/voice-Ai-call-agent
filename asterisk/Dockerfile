FROM alpine:3.20

RUN apk add --no-cache \
      asterisk \
      curl \
      gettext \
      bash

COPY config/asterisk.conf /etc/asterisk/asterisk.conf
COPY config/modules.conf /etc/asterisk/modules.conf
COPY config/logger.conf /etc/asterisk/logger.conf
COPY config/http.conf /etc/asterisk/http.conf
COPY config/rtp.conf /etc/asterisk/rtp.conf
COPY config/extensions.conf /etc/asterisk/extensions.conf
COPY config/ari.conf.template /etc/asterisk/ari.conf.template
COPY config/pjsip.conf.template /etc/asterisk/pjsip.conf.template
COPY entrypoint.sh /entrypoint.sh

RUN chmod +x /entrypoint.sh && \
    chown -R asterisk:asterisk /etc/asterisk /var/log/asterisk /var/lib/asterisk /var/spool/asterisk /var/run/asterisk

EXPOSE 5060/udp 5060/tcp 8088/tcp 10000-10020/udp

ENTRYPOINT ["/entrypoint.sh"]
