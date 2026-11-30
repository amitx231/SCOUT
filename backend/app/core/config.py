from decimal import Decimal
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "postgresql://scout:scout@localhost:5432/scout"
    app_origin: str = "http://localhost:3000"
    local_demo: bool = False
    hosted_demo: bool = False
    hosted_worker: bool = False
    demo_email: str = "alex@scout.test"
    demo_password: str = "scout-local-demo"
    session_secret: str = ""
    secure_cookies: bool = True
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    retention_days: int = Field(90, ge=1, le=3650)
    free_tier_only: bool = True
    enable_real_calls: bool = False
    voice_provider: Literal["simulated", "bolna"] = "simulated"
    max_concurrent_calls: int = Field(1, ge=1, le=2)
    max_call_duration_seconds: int = Field(300, ge=60, le=300)
    max_calls_per_batch: int = Field(3, ge=1, le=3)
    auto_retry_calls: bool = False
    auto_top_up: bool = False
    allow_real_candidate_cloud_llm: bool = False
    bolna_api_key: str = ""
    bolna_agent_id: str = ""
    bolna_agent_version_id: str = ""
    bolna_shared_india_verified: bool = False
    bolna_verified_numbers: str = ""
    bolna_webhook_secret: str = ""
    bolna_recording_disabled_verified: bool = False
    bolna_trial_only_verified: bool = False
    bolna_wallet_usd_verified: bool = False
    bolna_verified_duration_seconds: int = 0
    bolna_trial_budget_usd: Decimal = Field(Decimal("0"), ge=0, le=5)
    bolna_max_cost_per_increment_usd: Decimal = Field(Decimal("0"), ge=0)
    bolna_billing_increment_seconds: int = Field(60, ge=1, le=60)
    bolna_fixed_cost_usd: Decimal = Field(Decimal("0"), ge=0)
    gemini_api_key: str = ""
    gemini_free_project_verified: bool = False
    gemini_requests_per_minute: int = Field(2, ge=1, le=5)
    gemini_requests_per_day: int = Field(20, ge=1, le=50)
    gemini_model: Literal["gemini-3.1-flash-lite", "gemini-2.5-flash-lite"] = "gemini-3.1-flash-lite"
    ollama_model: str = ""
    ollama_url: str = "http://127.0.0.1:11434"

    def real_call_configured(self) -> bool:
        return bool(
            not self.hosted_worker and self.voice_provider == "bolna" and self.enable_real_calls and self.free_tier_only
            and not self.auto_top_up and self.bolna_trial_only_verified
            and self.bolna_recording_disabled_verified and self.bolna_api_key
            and self.bolna_agent_id and self.bolna_agent_version_id and self.bolna_shared_india_verified
            and self.bolna_wallet_usd_verified
            and len(self.bolna_webhook_secret) >= 32 and self.bolna_verified_numbers
            and 0 < self.bolna_verified_duration_seconds <= self.max_call_duration_seconds
            and self.bolna_trial_budget_usd > 0 and self.bolna_max_cost_per_increment_usd > 0
        )


settings = Settings()
