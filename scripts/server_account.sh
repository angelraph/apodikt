#!/usr/bin/env bash
# Makes a limited account for Apodikt on a server that also runs other things.
# Run it once as root, with the public half of the login key:
#
#   ssh root@SERVER bash -s -- ssh-ed25519 AAAA... < scripts/server_account.sh
#
# It adds a user called "apodikt" with no password and no admin rights, holds
# that user to 2 processor cores and 2 GB of memory, lets its programs keep
# running after logout, and opens port 8090 if the ufw firewall is on.
# It installs nothing and restarts nothing. Running it twice is safe.
#
# To undo it all, as root (this deletes everything in /home/apodikt):
#   loginctl disable-linger apodikt; loginctl terminate-user apodikt
#   rm -r "/etc/systemd/system/user-$(id -u apodikt).slice.d"
#   userdel -r apodikt; systemctl daemon-reload; ufw delete allow 8090/tcp

set -euo pipefail

USER_NAME=apodikt
LABEL="Apodikt validator and miner"
PORT=8090

stop() {
  echo "Stopped: $*" >&2
  exit 1
}

main() {
  local key="$*" uid home keys limits

  [[ $EUID -eq 0 ]] || stop "run this as root"
  [[ $key =~ ^ssh-ed25519\ [A-Za-z0-9+/=]+(\ [A-Za-z0-9._@-]+)?$ ]] ||
    stop "pass one ssh-ed25519 public key"

  if id "$USER_NAME" >/dev/null 2>&1; then
    [[ "$(getent passwd "$USER_NAME" | cut -d: -f5)" == "$LABEL"* ]] ||
      stop "a user called $USER_NAME already exists and is not ours"
  else
    if [[ -n "$(ss -Htln "sport = :$PORT")" ]]; then
      stop "port $PORT is already in use"
    fi
    useradd --create-home --shell /bin/bash --comment "$LABEL" "$USER_NAME"
  fi

  uid=$(id -u "$USER_NAME")
  home=$(getent passwd "$USER_NAME" | cut -d: -f6)
  chmod 700 "$home"

  # Limits first, so nothing this user starts can run without them.
  limits="/etc/systemd/system/user-$uid.slice.d"
  mkdir -p "$limits"
  cat >"$limits/50-apodikt.conf" <<'CONF'
[Slice]
CPUQuota=200%
CPUWeight=50
MemoryMax=2G
MemorySwapMax=0
TasksMax=512
CONF
  systemctl daemon-reload
  loginctl enable-linger "$USER_NAME"

  keys="$home/.ssh/authorized_keys"
  install -d -m 700 -o "$USER_NAME" -g "$USER_NAME" "$home/.ssh"
  touch "$keys"
  grep -qxF "$key" "$keys" || echo "$key" >>"$keys"
  chown "$USER_NAME:$USER_NAME" "$keys"
  chmod 600 "$keys"

  if command -v ufw >/dev/null && [[ "$(ufw status)" == "Status: active"* ]]; then
    ufw allow "$PORT/tcp" comment "Apodikt validator"
  else
    echo "The ufw firewall is off, so it was left alone."
  fi

  echo
  echo "Account:  $(id "$USER_NAME")"
  systemctl show "user-$uid.slice" -p CPUQuotaPerSecUSec -p MemoryMax -p TasksMax
  echo "Login rules: $(sshd -T 2>/dev/null | grep -E '^(allow|deny)(users|groups)' || echo none)"
  echo "Done. The Apodikt account is ready."
}

main "$@" </dev/null
