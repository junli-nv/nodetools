"""Concrete Generic and HGX product identities used by detection and routing."""
from typing import NamedTuple


class Product(NamedTuple):
    vendor: str
    name: str
    platform: str
    generation: str
    adapter: str


PRODUCTS = (
    Product('nvidia', 'DGXB300', 'hgx', 'b300', 'dgx300'),
    Product('hpe', 'PROLIANT DL325 GEN10 PLUS', 'generic', 'gen10plus', 'dl325'),
    Product('hpe', 'PROLIANT DL380 GEN11', 'generic', 'gen11', 'dl380'),
    Product('dell', 'POWEREDGE XE9780', 'hgx', 'b300', 'xe9780'),
    Product('smc', 'SYS-822GS-NB3RT', 'hgx', 'b300', 'smc300'),
    Product('smc', 'SYS-822GS-NBRT', 'hgx', 'b200', 'smc200'),
    Product('kaytus', 'KR9288-X3-A0-F0-01', 'hgx', 'b300', 'kr9288'),
    Product('aivres', 'KR9288-X3-A0-F0-01', 'hgx', 'b300', 'kr9288'),
)
