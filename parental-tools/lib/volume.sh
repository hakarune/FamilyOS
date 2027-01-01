#!/bin/sh
# The volume cap: the sound card's own level, which only root can set
# through these tools. Every app's volume control works below it, so none
# can get louder (the launcher also stops mpv amplifying past 100%).
#
# POSIX sh: sourced by familyos-volume and the familyos-volume-cap init
# script, which re-applies the cap at every boot.

VOLUME_CAP_FILE="${VOLUME_CAP_FILE:-/var/lib/familyos/volume-cap}"
DEFAULT_VOLUME_CAP=65  # Project_Vault/Audio Architecture.md

valid_volume_cap() {
    case "$1" in
        ''|*[!0-9]*|????*) return 1 ;;
    esac
    [ "$1" -le 100 ]
}

saved_volume_cap() {
    _cap="$(cat "$VOLUME_CAP_FILE" 2>/dev/null)" || _cap=
    valid_volume_cap "$_cap" || _cap="$DEFAULT_VOLUME_CAP"
    echo "$_cap"
}

# Applies to every sound card (HDMI and built-in are often separate).
# Cards without a Master control are capped on each output they do have.
apply_volume_cap() {
    _applied=
    for _dir in "${ALSA_PROC:-/proc/asound}"/card[0-9]*; do
        [ -d "$_dir" ] || continue
        _card="${_dir##*card}"
        if amixer -q -c "$_card" sset Master "$1%" unmute 2>/dev/null ||
           amixer -q -c "$_card" sset Master "$1%" 2>/dev/null; then
            _applied=1
            continue
        fi
        for _control in PCM Speaker Headphone; do
            if amixer -q -c "$_card" sset "$_control" "$1%" 2>/dev/null; then
                _applied=1
            fi
        done
    done
    [ -n "$_applied" ]
}
