"""Cost summary and provider status schemas."""

from pydantic import BaseModel, Field

from app.schemas.project import CostRecordResponse


class ProjectCostSummary(BaseModel):
    project_id: str
    estimated_total_usd: float = 0.0
    actual_total_usd: float = 0.0
    by_provider: dict[str, float] = Field(default_factory=dict)
    by_model: dict[str, float] = Field(default_factory=dict)
    records: list[CostRecordResponse] = Field(default_factory=list)


class GlobalCostSummary(BaseModel):
    cost_tracking_enabled: bool
    monthly_budget_usd: float
    current_month_estimated_usd: float = 0.0
    current_month_actual_usd: float = 0.0
    remaining_budget_usd: float = 0.0
    budget_exceeded: bool = False
    require_approval_before_expensive_generation: bool = True
    by_provider: dict[str, float] = Field(default_factory=dict)
    by_model: dict[str, float] = Field(default_factory=dict)


class TaskProviderStatus(BaseModel):
    task_type: str
    provider: str
    model: str
    api_key_configured: bool
    supported_capabilities: list[str]
    is_valid: bool
    status: str
    message: str
    fallback_provider: str | None = None
    fallback_model: str | None = None
    fallback_ready: bool = False


class ProviderCapabilitiesItem(BaseModel):
    provider: str
    display_name: str
    capabilities: list[str]
    requires_api_key: bool
    api_key_configured: bool
    sample_models: list[str]
    notes: str


class SystemToolStatus(BaseModel):
    name: str
    installed: bool
    executable: str | None = None
    required_from_phase: str
    note: str


class ProvidersStatusResponse(BaseModel):
    default_provider: str
    tasks: list[TaskProviderStatus]
    system_tools: list[SystemToolStatus] = Field(default_factory=list)


class ProvidersCapabilitiesResponse(BaseModel):
    providers: list[ProviderCapabilitiesItem]
