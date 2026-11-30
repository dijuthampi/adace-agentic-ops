from datetime import date
from decimal import Decimal
from typing import Any, List, Optional, Union
from pydantic import BaseModel, ConfigDict, Field, field_validator


def _coerce_status_str(v: Any) -> str:
    """Helper to convert status 1/0, boolean, None, or string to 'active'/'inactive' or str(v)."""
    if v is None:
        return "active"
    if v == 1 or v == "1" or v is True:
        return "active"
    if v == 0 or v == "0" or v is False:
        return "inactive"
    return str(v)


def _coerce_state_str(v: Any) -> str:
    """Helper to convert state 1/0, boolean, None, or string to 'enabled'/'paused' or str(v)."""
    if v is None:
        return "enabled"
    if v == 1 or v == "1" or v is True:
        return "enabled"
    if v == 0 or v == "0" or v is False:
        return "paused"
    return str(v)


class SellerGuardrailsSchema(BaseModel):
    """Configured safety caps and threshold guardrails for an AdAce seller."""

    model_config = ConfigDict(from_attributes=True)

    max_bid_cap: Decimal = Field(default=Decimal("50.00"), description="Hard upper limit for individual keyword or adgroup bids")
    max_budget_cap: Decimal = Field(default=Decimal("2000.00"), description="Hard upper limit for daily campaign budget")
    neg_key_max_no_orders: int = Field(default=10, description="Click threshold with zero orders before auto-negation")
    activated: bool = Field(default=True, description="Whether optimization is actively enabled")
    status: Union[str, int] = Field(default="active", description="Seller account status ('active', 'paused', etc.)")

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v: Any) -> str:
        return _coerce_status_str(v)

    @field_validator("max_bid_cap", mode="before")
    @classmethod
    def coerce_max_bid(cls, v: Any) -> Decimal:
        if v is None or v == "":
            return Decimal("50.00")
        return Decimal(str(v))

    @field_validator("max_budget_cap", mode="before")
    @classmethod
    def coerce_max_budget(cls, v: Any) -> Decimal:
        if v is None or v == "":
            return Decimal("2000.00")
        return Decimal(str(v))

    @field_validator("neg_key_max_no_orders", mode="before")
    @classmethod
    def coerce_neg_key_max(cls, v: Any) -> int:
        if v is None or v == "":
            return 10
        return int(v)

    @field_validator("activated", mode="before")
    @classmethod
    def coerce_activated(cls, v: Any) -> bool:
        if v is None:
            return True
        if isinstance(v, (int, float)):
            return bool(v)
        if isinstance(v, str):
            return v.lower() not in ("0", "false", "inactive", "no")
        return bool(v)


# Alias for singular/plural naming compatibility
SellerGuardrailSchema = SellerGuardrailsSchema


class CommunicationSettingsSchema(BaseModel):
    """Communication approval settings and Human-In-The-Loop gate rules."""

    model_config = ConfigDict(from_attributes=True)

    seller_id: int
    day_parting_option: int = Field(default=1, description="1 = Active, 0 = Disabled")
    increase_budget_option: int = Field(default=2, description="1 = Pre-approved (Autonomous), 2 = Approval required (HITL)")
    requires_hitl_approval: bool = Field(default=True, description="True if budget increases require human sign-off")

    @field_validator("day_parting_option", mode="before")
    @classmethod
    def coerce_day_parting(cls, v: Any) -> int:
        if v is None or v == "":
            return 1
        return int(v)

    @field_validator("increase_budget_option", mode="before")
    @classmethod
    def coerce_increase_budget(cls, v: Any) -> int:
        if v is None or v == "":
            return 2
        return int(v)

    @field_validator("requires_hitl_approval", mode="before")
    @classmethod
    def coerce_requires_hitl(cls, v: Any) -> bool:
        if v is None:
            return True
        return bool(v)


class CampaignMetricSummarySchema(BaseModel):
    """Latest aggregated campaign metrics and spend utilization."""

    model_config = ConfigDict(from_attributes=True)

    status_date: Optional[date] = Field(default=None)
    impressions: int = Field(default=0)
    clicks: int = Field(default=0)
    spend: Decimal = Field(default=Decimal("0.00"))
    orders: int = Field(default=0)
    sales: Decimal = Field(default=Decimal("0.00"))
    roas: Decimal = Field(default=Decimal("0.00"))
    acos: Decimal = Field(default=Decimal("0.00"))
    budget_utilization_pct: Optional[float] = Field(
        None,
        description="Percentage of campaign budget spent on the given status date",
    )

    @field_validator("impressions", "clicks", "orders", mode="before")
    @classmethod
    def coerce_int_metrics(cls, v: Any) -> int:
        if v is None or v == "":
            return 0
        return int(v)

    @field_validator("spend", "sales", "roas", "acos", mode="before")
    @classmethod
    def coerce_decimal_metrics(cls, v: Any) -> Decimal:
        if v is None or v == "":
            return Decimal("0.00")
        return Decimal(str(v))

    @field_validator("budget_utilization_pct", mode="before")
    @classmethod
    def coerce_utilization(cls, v: Any) -> Optional[float]:
        if v is None or v == "":
            return None
        return float(v)


class CampaignOptimizerSchema(BaseModel):
    """AdAce Optimizer Rules and DNT (Do Not Touch) Guardrails per Campaign."""

    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    seller_id: Optional[int] = None
    campaign_id: Optional[int] = None
    campaign_str_id: Optional[str] = None
    dnt: bool = Field(default=False, description="1=Do Not Touch, 0=Allow optimization")
    daily_budget: Decimal = Field(default=Decimal("0.00"))
    budget_rule: Optional[str] = Field(default="standard")
    target_acos: Optional[Decimal] = Field(default=Decimal("25.00"))
    neg_term_opt: int = Field(default=1)
    neg_key_max_no_orders: int = Field(default=10)

    @field_validator("dnt", mode="before")
    @classmethod
    def coerce_dnt(cls, v: Any) -> bool:
        if v is None:
            return False
        if v == 1 or v == "1" or v is True:
            return True
        if v == 0 or v == "0" or v is False:
            return False
        return bool(v)

    @field_validator("daily_budget", mode="before")
    @classmethod
    def coerce_daily_budget(cls, v: Any) -> Decimal:
        if v is None or v == "":
            return Decimal("0.00")
        return Decimal(str(v))

    @field_validator("target_acos", mode="before")
    @classmethod
    def coerce_target_acos(cls, v: Any) -> Optional[Decimal]:
        if v is None or v == "":
            return None
        return Decimal(str(v))

    @field_validator("neg_term_opt", "neg_key_max_no_orders", mode="before")
    @classmethod
    def coerce_optimizer_ints(cls, v: Any) -> int:
        if v is None or v == "":
            return 1
        return int(v)


class CampaignOverviewSchema(BaseModel):
    """High-level summary of a campaign, its optimizer rules, and recent performance."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    campaign_name: str = Field(default="")
    campaign_str_id: str = Field(default="")
    campaign_type: str = Field(default="sp")
    targeting_type: str = Field(default="manual")
    state: Union[str, int] = Field(default="enabled")
    status: Optional[Union[str, int]] = Field(default="active")
    budget: Decimal = Field(default=Decimal("0.00"))
    dnt: bool = Field(default=False, description="Do Not Touch flag. When true, autonomous agents must never modify this campaign")
    budget_rule: Optional[str] = Field(None, description="Optimizer budget scaling strategy")
    target_acos: Optional[Decimal] = Field(None, description="Target ACOS configured in optimizer")
    recent_metric: Optional[CampaignMetricSummarySchema] = Field(None, description="Latest daily performance metric")

    @field_validator("state", mode="before")
    @classmethod
    def coerce_state(cls, v: Any) -> str:
        return _coerce_state_str(v)

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v: Any) -> str:
        return _coerce_status_str(v)

    @field_validator("dnt", mode="before")
    @classmethod
    def coerce_dnt(cls, v: Any) -> bool:
        if v is None:
            return False
        if v == 1 or v == "1" or v is True:
            return True
        if v == 0 or v == "0" or v is False:
            return False
        return bool(v)

    @field_validator("budget", mode="before")
    @classmethod
    def coerce_budget(cls, v: Any) -> Decimal:
        if v is None or v == "":
            return Decimal("0.00")
        return Decimal(str(v))

    @field_validator("target_acos", mode="before")
    @classmethod
    def coerce_target_acos(cls, v: Any) -> Optional[Decimal]:
        if v is None or v == "":
            return None
        return Decimal(str(v))

    @field_validator("campaign_name", "campaign_str_id", "campaign_type", "targeting_type", mode="before")
    @classmethod
    def coerce_str_fields(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v)


class CampaignSchema(BaseModel):
    """Detailed campaign schema matching database entities."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    seller_id: Optional[int] = None
    campaign_name: str = Field(default="")
    campaign_str_id: str = Field(default="")
    campaign_type: str = Field(default="sp")
    targeting_type: str = Field(default="manual")
    state: Union[str, int] = Field(default="enabled")
    budget_type: str = Field(default="daily")
    budget: Decimal = Field(default=Decimal("0.00"))
    status: Optional[Union[str, int]] = Field(default="active")
    dnt: bool = Field(default=False)
    optimizer: Optional[CampaignOptimizerSchema] = None
    metrics: List[CampaignMetricSummarySchema] = Field(default_factory=list)

    @field_validator("state", mode="before")
    @classmethod
    def coerce_state(cls, v: Any) -> str:
        return _coerce_state_str(v)

    @field_validator("status", mode="before")
    @classmethod
    def coerce_status(cls, v: Any) -> str:
        return _coerce_status_str(v)

    @field_validator("dnt", mode="before")
    @classmethod
    def coerce_dnt(cls, v: Any) -> bool:
        if v is None:
            return False
        if v == 1 or v == "1" or v is True:
            return True
        if v == 0 or v == "0" or v is False:
            return False
        return bool(v)

    @field_validator("budget", mode="before")
    @classmethod
    def coerce_budget(cls, v: Any) -> Decimal:
        if v is None or v == "":
            return Decimal("0.00")
        return Decimal(str(v))

    @field_validator("campaign_name", "campaign_str_id", "campaign_type", "targeting_type", "budget_type", mode="before")
    @classmethod
    def coerce_str_fields(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v)


class SellerOverviewResponse(BaseModel):
    """Complete seller overview including guardrails, HITL flags, and campaigns."""

    model_config = ConfigDict(from_attributes=True)

    seller_id: int
    seller_name: str = Field(default="")
    seller_type: str = Field(default="seller")
    account_id: str = Field(default="")
    profile_id: str = Field(default="")
    guardrails: SellerGuardrailsSchema
    communication_settings: Optional[CommunicationSettingsSchema] = None
    campaigns: List[CampaignOverviewSchema] = Field(default_factory=list)

    @field_validator("seller_name", "seller_type", "account_id", "profile_id", mode="before")
    @classmethod
    def coerce_str_fields(cls, v: Any) -> str:
        if v is None:
            return ""
        return str(v)
