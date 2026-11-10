#!/usr/bin/env bash
# Sourced by the two guarded throwaway-container fixtures, before any layout.
# The runner mounts only its public CA bundle read-only; no host credentials.
setup_error() { echo "SETUP ERROR: $*; no attack assertions ran" >&2; exit 2; }
[ -s /run/fixture-ca.pem ] || setup_error "mount the public CA bundle read-only"
sed -i -e 's#http://archive.ubuntu.com/#https://archive.ubuntu.com/#g' \
  -e 's#http://security.ubuntu.com/#https://security.ubuntu.com/#g' \
  /etc/apt/sources.list.d/ubuntu.sources || setup_error "cannot select Ubuntu HTTPS sources"
apt_options=(-o Acquire::https::CaInfo=/run/fixture-ca.pem -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 -o Acquire::Retries=0)
timeout 120 apt-get "${apt_options[@]}" -o APT::Update::Error-Mode=any update -qq ||
  setup_error "Ubuntu package index unavailable"
DEBIAN_FRONTEND=noninteractive timeout 120 apt-get "${apt_options[@]}" install -y -qq \
  python3 openssl sudo curl python3-yaml python3-jinja2 || setup_error "fixture package installation failed"
for tool in python3 openssl sudo visudo curl; do
  command -v "$tool" >/dev/null || setup_error "missing $tool after installation"
done
python3 -I -c 'import yaml, jinja2' || setup_error "missing Python fixture modules"
[ -d /etc/sudoers.d ] || setup_error "missing sudoers directory"
