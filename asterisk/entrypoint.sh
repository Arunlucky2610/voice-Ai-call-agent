#!/usr/bin/env bash
set -euo pipefail

export ASTERISK_ARI_USERNAME="${ASTERISK_ARI_USERNAME:-voicepulse}"
export ASTERISK_ARI_PASSWORD="${ASTERISK_ARI_PASSWORD:-change-asterisk-ari-password}"
export ASTERISK_EXT_1001_PASSWORD="${ASTERISK_EXT_1001_PASSWORD:-softphone-1001-dev}"
export ASTERISK_EXT_1002_PASSWORD="${ASTERISK_EXT_1002_PASSWORD:-softphone-1002-dev}"

envsubst '${ASTERISK_ARI_USERNAME} ${ASTERISK_ARI_PASSWORD}' \
  < /etc/asterisk/ari.conf.template > /etc/asterisk/ari.conf

envsubst '${ASTERISK_EXT_1001_PASSWORD} ${ASTERISK_EXT_1002_PASSWORD}' \
  < /etc/asterisk/pjsip.conf.template > /etc/asterisk/pjsip.conf

chown asterisk:asterisk /etc/asterisk/ari.conf /etc/asterisk/pjsip.conf
chmod 640 /etc/asterisk/ari.conf /etc/asterisk/pjsip.conf

exec /usr/sbin/asterisk -f -U asterisk -G asterisk -vvv
