from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env.local",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files"
    backend_port: int = 59917
    frontend_port: int = 40926
    embed_svc_port: int = 31107
    qdrant_url: str = "http://127.0.0.1:41146"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-4-7"
    project_root: str = "/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph"
    raw_corpus_dir: str = ""
    test_database_url: str = "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files_test"


settings = Settings()
