from __future__ import annotations

from ipaddress import IPv4Address, IPv4Network
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

POINT_TO_POINT_SIZE = 2

DEFAULT_TELEGRAM_NETWORKS = [
    IPv4Network("149.154.160.0/20"),
    IPv4Network("91.108.4.0/22"),
]


class IPFilter:
    def __init__(self, ips: Sequence[str | IPv4Network | IPv4Address] | None = None):
        self._allowed_ips: set[IPv4Address] = set()
        self._networks: set[IPv4Network] = set()

        if ips:
            self.allow(*ips)

    def allow(self, *ips: str | IPv4Network | IPv4Address) -> None:
        for ip in ips:
            self.allow_ip(ip)

    def allow_ip(self, ip: str | IPv4Network | IPv4Address) -> None:
        if isinstance(ip, str):
            ip = IPv4Network(ip) if "/" in ip else IPv4Address(ip)
        if isinstance(ip, IPv4Address):
            self._allowed_ips.add(ip)
        elif isinstance(ip, IPv4Network):
            self._networks.add(ip)
        else:
            msg = f"Invalid type of ipaddress: {type(ip)} ('{ip}')"
            raise ValueError(msg)

    @classmethod
    def default(cls) -> IPFilter:
        return cls(DEFAULT_TELEGRAM_NETWORKS)

    def check(self, ip: str | IPv4Address) -> bool:
        if not isinstance(ip, IPv4Address):
            ip = IPv4Address(ip)
        # Keep IPv4Network.hosts() semantics without allocating every address.
        return ip in self._allowed_ips or any(
            ip in network
            and (network.num_addresses <= POINT_TO_POINT_SIZE or ip not in (network.network_address, network.broadcast_address))
            for network in self._networks
        )

    def __contains__(self, item: str | IPv4Address) -> bool:
        return self.check(item)
