#!/bin/sh
# Carries the parent's password across reboots.
#
# /etc/shadow lives in the live system's tmpfs layer, so on its own a
# changed password reverts to the image's public default at every boot.
# familyos-set-password saves the new HASH (never the password) under
# /var/lib/familyos, a live-boot persistence union point, and the
# familyos-parent-password init script puts it back before any login
# prompt starts. /etc/shadow itself is deliberately not persisted: that
# would also carry every other account's state across image upgrades.
#
# POSIX sh: sourced by both bash scripts and a #!/bin/sh init script.

PARENT_HASH_FILE="${PARENT_HASH_FILE:-/var/lib/familyos/parent-password.hash}"

# Only a crypt(3) "$id$..." string: no separators that could alter
# another shadow field, and no empty/"*"/"!" value that would change the
# account from password-protected to something else.
_valid_parent_hash() {
    case "$1" in
        *[!A-Za-z0-9./\$,=_-]*) return 1 ;;
        \$*\$?*) return 0 ;;
        *) return 1 ;;
    esac
}

# True only when a persistence partition is mounted over the directory.
parent_password_persists() {
    mountpoint -q "$(dirname "$PARENT_HASH_FILE")"
}

save_parent_password() {
    _hash="$(getent shadow parent | cut -d: -f2)"
    _valid_parent_hash "$_hash" || return 1
    # Written beside the target, then renamed, so losing power mid-write
    # cannot leave a truncated hash. umask keeps it root-only throughout.
    (umask 077 && printf '%s\n' "$_hash" > "$PARENT_HASH_FILE.new") || return 1
    mv -f "$PARENT_HASH_FILE.new" "$PARENT_HASH_FILE" || return 1
    sync
}

restore_parent_password() {
    [ -f "$PARENT_HASH_FILE" ] || return 0
    _hash="$(cat "$PARENT_HASH_FILE")"
    if ! _valid_parent_hash "$_hash"; then
        echo "familyos: ignoring invalid $PARENT_HASH_FILE" >&2
        return 1
    fi
    printf 'parent:%s\n' "$_hash" | chpasswd -e
}
