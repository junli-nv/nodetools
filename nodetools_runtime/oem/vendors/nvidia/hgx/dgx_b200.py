from .dgx import DgxBlackwell


class DgxB200(DgxBlackwell):
    """Retain the original Blackwell behavior without B300 evidence."""

    product_name = "DGX B200"
