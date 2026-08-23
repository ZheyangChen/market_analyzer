from market_analyzer.analysis.dimensions.base import (
    MIN_CROSS_SECTION,
    DimensionModule,
    measure_universe,
    normalize_composite_cross_section,
    normalize_cross_section,
)
from market_analyzer.analysis.dimensions.quality import QualityDimension
from market_analyzer.analysis.dimensions.quality_ttm import TtmQualityDimension

# Dimensions that have been implemented and are wired into layer 3. New dimensions are added here
# only after they have a standalone backtest showing they carry signal on their own; combining a
# dimension that cannot beat chance alone produces confident noise.
ACTIVE_DIMENSIONS: tuple[DimensionModule, ...] = (QualityDimension(),)

__all__ = [
    "ACTIVE_DIMENSIONS",
    "MIN_CROSS_SECTION",
    "DimensionModule",
    "QualityDimension",
    "TtmQualityDimension",
    "measure_universe",
    "normalize_composite_cross_section",
    "normalize_cross_section",
]
