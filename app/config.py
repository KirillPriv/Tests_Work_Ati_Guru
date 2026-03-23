from pydantic import BaseModel


class Settings(BaseModel):
    database_url: str = "sqlite:///./app.db"
    bank_base_url: str = "https://bank.api"
    bank_timeout_seconds: float = 5.0


settings = Settings()
