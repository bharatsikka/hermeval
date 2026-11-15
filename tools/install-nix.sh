#!/bin/sh
# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
# Install Nix on a rented Linux machine that is a container: logged in as
# root, no systemd, no privileges to create build sandboxes. Safe to run
# again. Afterwards, in each new shell:
#
#   . /etc/profile.d/nix-hermeval.sh
set -eu

if [ -e /etc/profile.d/nix-hermeval.sh ]; then
  echo "Nix is already installed."
  exit 0
fi

if command -v apt-get >/dev/null; then
  apt-get update -qq
  apt-get install -y -qq curl xz-utils git ca-certificates >/dev/null
fi

mkdir -p /etc/nix
cat > /etc/nix/nix.conf <<'CONF'
experimental-features = nix-command flakes
# A container cannot create the namespaces Nix's build sandbox needs.
sandbox = false
filter-syscalls = false
# Single-user install as root: build as root, without build users.
build-users-group =
# llama.cpp and Ollama built with CUDA (`nix develop .#gpu`) come ready-built
# from the NixOS CUDA cache; its key is the one published on
# https://wiki.nixos.org/wiki/CUDA.
extra-substituters = https://cache.nixos-cuda.org
extra-trusted-public-keys = cache.nixos-cuda.org:74DUi4Ye579gUqzH4ziL9IyiJBlDpMRn9MBN8oNan9M=
CONF

# The installer would use sudo for this; root containers often have none.
mkdir -m 0755 -p /nix
export USER="${USER:-root}"

curl --fail --location --silent --show-error https://nixos.org/nix/install -o /tmp/nix-install
sh /tmp/nix-install --no-daemon --yes

# Nix's own profile script does nothing when USER is unset, as it is in some
# containers; this one sets it first.
mkdir -p /etc/profile.d
cat > /etc/profile.d/nix-hermeval.sh <<'PROFILE'
export USER="${USER:-root}"
. "$HOME/.nix-profile/etc/profile.d/nix.sh"
PROFILE
. /etc/profile.d/nix-hermeval.sh
nix --version
