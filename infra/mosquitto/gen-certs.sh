#!/usr/bin/env bash
# Generate a local CA + broker cert for the RAFA MQTT broker (SEC-2).
# Self-signed, LAN-only — these never touch the internet. Output is gitignored.
#
#   bash infra/mosquitto/gen-certs.sh [broker-hostname-or-ip]
set -euo pipefail

CN="${1:-rafa-brain.local}"
DIR="$(cd "$(dirname "$0")" && pwd)/certs"
mkdir -p "$DIR"
cd "$DIR"

# 1. Local CA
openssl genrsa -out ca.key 2048
openssl req -new -x509 -days 3650 -key ca.key -out ca.crt \
  -subj "/CN=RAFA-Local-CA"

# 2. Broker cert signed by the CA (CN must match how clients address the broker)
openssl genrsa -out broker.key 2048
openssl req -new -key broker.key -out broker.csr -subj "/CN=${CN}"
openssl x509 -req -in broker.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -out broker.crt -days 3650
rm -f broker.csr

chmod 600 ca.key broker.key
echo "Certs written to $DIR (CN=${CN}). Copy ca.crt to each client."
