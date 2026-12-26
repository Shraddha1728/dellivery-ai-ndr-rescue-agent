from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_env: str = "development"
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    tms_api_key: str = ""
    use_local_data: bool = True
    database_path: str = "./dellivery.db"
    enable_eval_hooks: bool = True
    reminder_delay_minutes: int = 30
    reminder_handoff_minutes: int = 30
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
