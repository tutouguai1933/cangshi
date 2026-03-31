from __future__ import annotations

from services.api.config import load_config
from services.api.routes.automation import register_automation_routes
from services.api.routes.bilibili import register_bilibili_routes
from services.api.routes.chat import register_chat_routes
from services.api.routes.douyin import register_douyin_routes
from services.api.routes.health import register_health_routes
from services.api.routes.imports import register_import_routes
from services.api.routes.knowledge import register_knowledge_routes
from services.api.routes.items import register_item_routes
from services.api.routes.search import register_search_routes
from services.api.routes.xiaohongshu import register_xiaohongshu_routes
from packages.storage.db import Database

try:
    from fastapi import FastAPI
except ImportError:
    FastAPI = None


config = load_config()
db = Database(config.database_path)
db.initialize()


def create_app():
    if FastAPI is None:
        raise RuntimeError(
            'FastAPI is not installed. Add the dependency with your approval, then run the API service again.'
        )

    app = FastAPI(title='Cangshi Phase 2 API')
    register_health_routes(app, config=config, db=db)
    register_item_routes(app, db=db)
    register_import_routes(app, config=config, db=db)
    register_search_routes(app, db=db)
    register_knowledge_routes(app, db=db, config=config)
    register_chat_routes(app, db=db, config=config)
    register_automation_routes(app, config=config, db=db)
    register_bilibili_routes(app, config=config, db=db)
    register_xiaohongshu_routes(app, config=config, db=db)
    register_douyin_routes(app, config=config, db=db)
    return app


app = create_app() if FastAPI is not None else None


if __name__ == '__main__':
    if app is None:
        print('FastAPI is not installed. The storage, import, and search modules are ready, but the web service cannot start yet.')
    else:
        print('Run with: python -m uvicorn services.api.main:app --reload')
