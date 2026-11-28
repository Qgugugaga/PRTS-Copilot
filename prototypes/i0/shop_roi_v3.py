"""Directed F01 fix. Keep V2's geometry and thresholds, use the stable title interior."""
from shop_roi import ShopLocator


class ShopLocatorV3(ShopLocator):
    # Keep the crop in reference coordinates so its center, not the old
    # full-title center, participates in the two-anchor transform.
    ANCHORS = ((135, 32, 161, 47), ShopLocator.ANCHORS[1])

    def __init__(self, reference):
        super().__init__(reference, 'v2')
