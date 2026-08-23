from __future__ import annotations

from dataclasses import dataclass, field

from market_analyzer.analysis.comparison import DecisionParams
from market_analyzer.analysis.dimensions import (
    DimensionModule,
    QualityDimension,
    TtmQualityDimension,
)
from market_analyzer.analysis.expectation import ExpectationParams
from market_analyzer.data.providers import CompanyDataProvider
from market_analyzer.layered_pipeline import LayeredPipeline

BASELINE_MODEL_VERSION = "quality-vertical-slice.v2"
TTM_QUALITY_MODEL_VERSION = "quality-ttm-challenger.v1"


@dataclass(frozen=True)
class AnalyzerModelSpec:
    """A frozen, reproducible combination of dimensions and decision parameters."""

    version: str
    dimensions: tuple[DimensionModule, ...]
    expectation_params: ExpectationParams = field(default_factory=ExpectationParams)
    decision_params: DecisionParams = field(default_factory=DecisionParams)

    def build_pipeline(self, provider: CompanyDataProvider) -> LayeredPipeline:
        return LayeredPipeline(
            provider=provider,
            dimensions=self.dimensions,
            expectation_params=self.expectation_params,
            decision_params=self.decision_params,
            model_version=self.version,
        )


MODEL_SPECS = {
    BASELINE_MODEL_VERSION: AnalyzerModelSpec(
        version=BASELINE_MODEL_VERSION,
        dimensions=(QualityDimension(),),
    ),
    TTM_QUALITY_MODEL_VERSION: AnalyzerModelSpec(
        version=TTM_QUALITY_MODEL_VERSION,
        dimensions=(TtmQualityDimension(),),
    ),
}


def model_spec(version: str = BASELINE_MODEL_VERSION) -> AnalyzerModelSpec:
    try:
        return MODEL_SPECS[version]
    except KeyError as exc:
        raise ValueError(
            f"unknown analyzer model {version!r}; choose from {sorted(MODEL_SPECS)}"
        ) from exc
