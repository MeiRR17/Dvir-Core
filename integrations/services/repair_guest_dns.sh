#!/bin/sh
# Repair only the dedicated Dvir guest's missing systemd-resolved stub.
set -eu
/opt/homebrew/bin/colima --profile dvir-core ssh -- sh -c '
set -eu
if getent ahostsv4 registry-1.docker.io >/dev/null; then
  echo "Guest DNS already works"
  exit 0
fi
test "$(readlink /etc/resolv.conf)" = "../run/systemd/resolve/stub-resolv.conf"
test ! -e /etc/resolv.conf.dvir-backup && test ! -L /etc/resolv.conf.dvir-backup
sudo grep -h "^DNS=192.168.5.2$" /run/systemd/netif/leases/* >/dev/null
sudo mv /etc/resolv.conf /etc/resolv.conf.dvir-backup
printf "nameserver 192.168.5.2\n" | sudo tee /etc/resolv.conf >/dev/null
if ! getent ahostsv4 registry-1.docker.io >/dev/null; then
  sudo rm /etc/resolv.conf
  sudo mv /etc/resolv.conf.dvir-backup /etc/resolv.conf
  exit 1
fi
echo "Dedicated guest DNS repaired and verified"
'
