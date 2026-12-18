#!/usr/bin/env bash
# Prepare an Ubuntu 22.04/24.04 VM (ARM64 or x86_64) for DataWorkbench.
# Run as root:  sudo bash deploy/bootstrap-ubuntu.sh
#
# It updates the system, installs Docker + the Compose plugin from Docker's
# official repository, enables unattended security updates, configures a
# minimal firewall (SSH/80/443) and creates /opt/dataworkbench.
# It does NOT change SSH configuration (do that manually and carefully) and
# does not start the application.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root: sudo bash deploy/bootstrap-ubuntu.sh" >&2
  exit 1
fi

echo "== Architecture =="
uname -m
echo "== Updating packages =="
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get upgrade -y

echo "== Base packages =="
apt-get install -y ca-certificates curl gnupg ufw unattended-upgrades fail2ban git

echo "== Docker (official repository) =="
install -m 0755 -d /etc/apt/keyrings
if [ ! -f /etc/apt/keyrings/docker.asc ]; then
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
fi
# shellcheck disable=SC1091
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -y
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

echo "== Unattended security upgrades =="
dpkg-reconfigure -f noninteractive unattended-upgrades || true

echo "== Firewall (SSH, HTTP, HTTPS) =="
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
ufw status verbose

echo "== Application directory =="
mkdir -p /opt/dataworkbench
chown "${SUDO_USER:-root}":"${SUDO_USER:-root}" /opt/dataworkbench 2>/dev/null || true

echo "== Versions =="
docker --version
docker compose version
echo
echo "Bootstrap done. Next: clone the repository into /opt/dataworkbench and follow docs/DEPLOYMENT_FROM_ZERO.md."
