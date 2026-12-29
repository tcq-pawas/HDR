#!/bin/sh

set -e

: "${DOMAIN:?DOMAIN must be set (e.g. x-realtors.in or hhectare.com)}"

# Only substitute ${DOMAIN} so Nginx variables ($host, $request_uri) remain intact
envsubst '${DOMAIN}' < /etc/nginx/templates/default.conf.template \
    > /etc/nginx/conf.d/default.conf

exec nginx -g "daemon off;"
