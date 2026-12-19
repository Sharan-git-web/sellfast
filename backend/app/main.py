import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from . import config
from .db import init_db
from .api.routes import router
from .api.platform_routes import router as platform_router
from .api.telangana_routes import router as telangana_router
from .api.conversation_routes import router as conversation_router
from .api.ai_routes import router as ai_router
from .api.multicrop_routes import router as multicrop_router
from .api.intelligence_routes import router as intelligence_router

class _RedactKeys(logging.Filter):
    """Defence in depth: scrub api-key / subscription-key values from any log record that reaches a handler."""
    import re as _re
    _pat = _re.compile(r"(api[-_]key|subscription[-_]key)(=|\":\s*\"|:\s*)[^&\s\"']+", _re.I)

    def filter(self, record):
        try:
            record.msg = self._pat.sub(r"\1\2***", record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


for _name in ("httpx", "httpcore"):          # these log full request URLs, which contain the data.gov.in key
    logging.getLogger(_name).setLevel(logging.WARNING)
logging.getLogger().addFilter(_RedactKeys())
for _h in logging.getLogger().handlers:
    _h.addFilter(_RedactKeys())
log = logging.getLogger("sellsmart")
app = FastAPI(title="Sell Smart AI API", docs_url=None if config.APP_ENV == "production" else "/docs",
              redoc_url=None, openapi_url=None if config.APP_ENV == "production" else "/openapi.json")
# No cookies/credentials are used, so credentials stay disabled; methods/headers are the minimum the app needs.
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_origin_regex=config.CORS_ORIGIN_REGEX,
                   allow_credentials=False, allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"], allow_headers=["content-type"])
init_db()
if config.APP_ENV == "production" and not config.SQLITE_PATH.startswith(("/data/", "/var/data/")):
    log.warning("SQLITE_PATH=%s is probably NOT on a persistent volume; sessions/caches reset on redeploy (see docs/DEPLOYMENT.md)", config.SQLITE_PATH)
app.include_router(router)
app.include_router(platform_router)
app.include_router(telangana_router)
app.include_router(conversation_router)
app.include_router(ai_router)
app.include_router(multicrop_router)
app.include_router(intelligence_router)
