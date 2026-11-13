#!/bin/sh
# Install Nix on a rented Linux machine that is a container: logged in as
# root, no systemd, no privileges to create build sandboxes. Safe to run
# again. Afterwards, in each new shell:
#
#   . "$HOME/.nix-profile/etc/profile.d/nix.sh"
set -eu

if [ -e "$HOME/.nix-profile/etc/profile.d/nix.sh" ]; then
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
CONF

# The installer would use sudo for this; root containers often have none.
mkdir -m 0755 -p /nix
export USER="${USER:-root}"

curl --fail --location --silent --show-error https://nixos.org/nix/install -o /tmp/nix-install
sh /tmp/nix-install --no-daemon --yes
. "$HOME/.nix-profile/etc/profile.d/nix.sh"
nix --version
