from __future__ import annotations


def register_health_routes(app, config, db) -> None:
    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "database_path": str(config.database_path),
            "data_dir": str(config.data_dir),
        }
