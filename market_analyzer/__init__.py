"""Market Analyzer package.

This package is intentionally organized around stable interfaces:
data providers collect inputs, analysis modules produce focused findings,
and report renderers turn those findings into human- and machine-readable
outputs.
"""

from market_analyzer.pipeline import AnalysisPipeline

__all__ = ["AnalysisPipeline"]
