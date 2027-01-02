#!/bin/bash
# Shared FamilyOS network-filtering rules, applied atomically via plain
# `iptables-restore` (no --noflush - its chain-replacement semantics
# for built-in chains are undocumented; FamilyOS owns the whole filter
# table on this appliance anyway, so a full-table replace is both
# simpler and unambiguous: the man page confirms default mode flushes
# the entire table before loading).
#
# Fail-safe default: internet is OFF until a parent explicitly enables
# it (see familyos-net-toggle and the familyos-net-lock boot script,
# overlays/etc/init.d/familyos-net-lock) - a hard power-cycle is always
# possible and outside software's control, so landing in "no WAN"
# after ANY reboot is the safer state for a kid-safety product.
#
# Callers must source lib/env-guard.sh before this file (for
# is_dry_run) - not sourced automatically here to keep this file
# focused/composable.

# Known public DoH resolvers, blocked in BOTH states as
# defense-in-depth against DNS-lockdown bypass. The primary mitigation
# is disabling DoH in the browser itself (see
# launcher/browser_kiosk.py's QTWEBENGINE_CHROMIUM_FLAGS) - this is a
# backstop against anything else that might try, and is NOT an
# exhaustive list. See parental-tools/README.md.
_FAMILYOS_DOH_BLOCK_RULES="
-A OUTPUT -d 1.1.1.1 -j DROP
-A OUTPUT -d 1.0.0.1 -j DROP
-A OUTPUT -d 8.8.8.8 -j DROP
-A OUTPUT -d 8.8.4.4 -j DROP
-A OUTPUT -d 9.9.9.9 -j DROP"

# The same resolvers' IPv6 addresses.
_FAMILYOS_DOH_BLOCK_RULES6="
-A OUTPUT -d 2606:4700:4700::1111 -j DROP
-A OUTPUT -d 2606:4700:4700::1001 -j DROP
-A OUTPUT -d 2001:4860:4860::8888 -j DROP
-A OUTPUT -d 2001:4860:4860::8844 -j DROP
-A OUTPUT -d 2620:fe::fe -j DROP"

# DNS may only go to the locked servers (the same two as
# overlays/etc/init.d/familyos-dns-lock): any other resolver, including
# the home router's, would skip the family filter. 853 is DNS-over-TLS.
_FAMILYOS_DNS_SERVERS="185.228.168.168 185.228.169.168"
_familyos_dns_rules() {
    local server proto port
    for proto in udp tcp; do
        for server in $1; do
            echo "-A OUTPUT -d $server -p $proto --dport 53 -j ACCEPT"
        done
        for port in 53 853; do
            echo "-A OUTPUT -p $proto --dport $port -j DROP"
        done
    done
}

# iptables only filters IPv4 - without a matching ip6tables ruleset,
# "off" leaves every IPv6 destination reachable. Skipped only when the
# kernel has no IPv6 at all (nothing to filter, and ip6tables-restore
# would fail).
_familyos_has_ipv6() {
    [ -e /proc/net/if_inet6 ]
}

apply_net_state() {
    local state="$1"
    local rules rules6 rc

    case "$state" in
        on)
            rules="*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT ACCEPT [0:0]
-A OUTPUT -o lo -j ACCEPT
$(_familyos_dns_rules "$_FAMILYOS_DNS_SERVERS")
${_FAMILYOS_DOH_BLOCK_RULES}
COMMIT"
            rules6="*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT ACCEPT [0:0]
-A OUTPUT -o lo -j ACCEPT
$(_familyos_dns_rules "")
${_FAMILYOS_DOH_BLOCK_RULES6}
COMMIT"
            ;;
        off)
            # The home network is blocked too - another device on it could
            # pass internet through. Only getting an address (DHCP) is
            # allowed, so turning internet on works straight away.
            rules="*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT DROP [0:0]
-A OUTPUT -o lo -j ACCEPT
-A OUTPUT -p udp --sport 68 --dport 67 -j ACCEPT
COMMIT"
            # IPv6's equivalent of DHCP: router and neighbour discovery.
            rules6="*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT DROP [0:0]
-A OUTPUT -o lo -j ACCEPT
-A OUTPUT -p ipv6-icmp --icmpv6-type 133 -j ACCEPT
-A OUTPUT -p ipv6-icmp --icmpv6-type 135 -j ACCEPT
-A OUTPUT -p ipv6-icmp --icmpv6-type 136 -j ACCEPT
COMMIT"
            ;;
        local)
            # Home devices only (a Jellyfin or Plex server, a printer) -
            # private addresses, plus mDNS for .local names. DNS servers
            # stay blocked: the home router's would be unfiltered.
            rules="*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT DROP [0:0]
-A OUTPUT -o lo -j ACCEPT
-A OUTPUT -p udp --sport 68 --dport 67 -j ACCEPT
$(_familyos_dns_rules "")
-A OUTPUT -d 10.0.0.0/8 -j ACCEPT
-A OUTPUT -d 172.16.0.0/12 -j ACCEPT
-A OUTPUT -d 192.168.0.0/16 -j ACCEPT
-A OUTPUT -d 169.254.0.0/16 -j ACCEPT
-A OUTPUT -d 224.0.0.251 -p udp --dport 5353 -j ACCEPT
COMMIT"
            rules6="*filter
:INPUT ACCEPT [0:0]
:FORWARD ACCEPT [0:0]
:OUTPUT DROP [0:0]
-A OUTPUT -o lo -j ACCEPT
$(_familyos_dns_rules "")
-A OUTPUT -d fe80::/10 -j ACCEPT
-A OUTPUT -d fc00::/7 -j ACCEPT
-A OUTPUT -d ff02::/16 -j ACCEPT
COMMIT"
            ;;
        *)
            echo "apply_net_state: unknown state '$state' (want on|local|off)" >&2
            return 1
            ;;
    esac

    if is_dry_run; then
        echo "[DRY RUN] would apply via iptables-restore:"
        echo "$rules"
        echo "[DRY RUN] would apply via ip6tables-restore:"
        echo "$rules6"
    else
        # Both are always attempted: callers run under `set -e`, and a
        # failure in one family must not leave the other unfiltered.
        rc=0
        echo "$rules" | iptables-restore -w 10 || rc=1
        if _familyos_has_ipv6; then
            echo "$rules6" | ip6tables-restore -w 10 || rc=1
        fi
        # For lib/wifi.py and the Parent Panel. Anything but a clean
        # success counts as off, which keeps Wi-Fi off.
        if [ "$rc" = 0 ]; then echo "$state"; else echo off; fi > /run/familyos-net-state
        return "$rc"
    fi
}
