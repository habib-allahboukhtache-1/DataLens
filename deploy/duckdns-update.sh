#!/usr/bin/env bash
# Keep the DuckDNS A record pointed at this VM's public IP.
#
# Install (on the VM):
#   sudo install -m 700 deploy/duckdns-update.sh /usr/local/bin/duckdns-update.sh
#   sudo tee /etc/duckdns.conf >/dev/null <<'EOF'
#   DUCKDNS_DOMAIN=your-subdomain
#   DUCKDNS_TOKEN=your-token
#   EOF
#   sudo chmod 600 /etc/duckdns.conf
#   (sudo crontab -l 2>/dev/null; echo "*/5 * * * * /usr/local/bin/duckdns-update.sh >> /var/log/duckdns.log 2>&1") | sudo crontab -
#
# The domain here is the subdomain WITHOUT .duckdns.org.
set -euo pipefail

if [ -f /etc/duckdns.conf ]; then
  # shellcheck disable=SC1091
  . /etc/duckdns.conf
fi

: "${DUCKDNS_DOMAIN:?DUCKDNS_DOMAIN is not set}"
: "${DUCKDNS_TOKEN:?DUCKDNS_TOKEN is not set}"

response=$(curl -fsS "https://www.duckdns.org/update?domains=${DUCKDNS_DOMAIN}&token=${DUCKDNS_TOKEN}&ip=")
if [ "$response" != "OK" ]; then
  echo "DuckDNS update failed: ${response}" >&2
  exit 1
fi
echo "$(date -Is) DuckDNS updated for ${DUCKDNS_DOMAIN}.duckdns.org"
