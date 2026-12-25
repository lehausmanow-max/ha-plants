"""Plants app: HTTP API and static UI, served through Home Assistant Ingress."""

import contextlib
import json
import logging
from datetime import date
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import checks, config, copies, ha, health, holiday, photos, register, reminders

log = logging.getLogger("plants")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
MAX_JSON = 64 * 1024
MAX_PHOTO = 40 * 1024 * 1024
MAX_COPY = 200 * 1024 * 1024


async def index(request: Request):
    # Asset links in index.html are relative, so they work under Ingress's path prefix.
    # {{v}} busts the browser cache after each update, and after each change during development.
    version = config.VERSION
    if version == "dev":
        version += f"-{max(int(f.stat().st_mtime) for f in STATIC_DIR.iterdir())}"
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8").replace("{{v}}", version)
    return HTMLResponse(html)


async def api_meta(request: Request):
    return JSONResponse({"name": "Plants", "version": config.VERSION, "running_in_ha": config.RUNNING_IN_HA})


# --- Plants and places -------------------------------------------------------
# Every change is a POST: Home Assistant's Ingress only streams large uploads for POST.
# Every change answers with the whole register, so the page never shows stale warnings.


async def read_body(request: Request, limit: int) -> bytes:
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, "That file is too large.")
        chunks.append(chunk)
    return b"".join(chunks)


async def read_json(request: Request) -> dict:
    try:
        data = json.loads(await read_body(request, MAX_JSON))
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise HTTPException(400, "The page sent something the app didn't understand. Reload and try again.")
    return data


def answer(**extra) -> JSONResponse:
    return JSONResponse({**register.everything(), "waiting": checks.waiting(), **extra})


async def api_register(request: Request):
    return answer()


async def api_check(request: Request):
    return JSONResponse(register.check(await read_json(request)))


async def api_place_add(request: Request):
    return answer(id=register.add_place(await read_json(request)))


async def api_place_edit(request: Request):
    register.edit_place(request.path_params["id"], await read_json(request))
    return answer()


async def api_place_remove(request: Request):
    register.remove_place(request.path_params["id"])
    return answer()


async def api_plant_add(request: Request):
    return answer(id=register.add_plant(await read_json(request)))


async def api_plant_edit(request: Request):
    register.edit_plant(request.path_params["id"], await read_json(request))
    return answer()


async def api_plant_remove(request: Request):
    register.remove_plant(request.path_params["id"])
    return answer()


async def api_plant_restore(request: Request):
    register.restore_plant(request.path_params["id"])
    return answer()


async def api_plant_care(request: Request):
    register.set_care(request.path_params["id"], request.path_params["job"], await read_json(request))
    return answer()


async def api_plant_damp(request: Request):
    plant_id = request.path_params["id"]
    if (await read_json(request)).get("undo") is True:
        register.undo_damp(plant_id)
    else:
        register.still_damp(plant_id)
    return answer()


async def api_plant_light(request: Request):
    register.set_light(request.path_params["id"], await read_json(request))
    return answer()


async def api_plant_photo(request: Request):
    plant_id = request.path_params["id"]
    register.require_plant(plant_id)
    data = await read_body(request, MAX_PHOTO)
    name = await run_in_threadpool(photos.store, plant_id, data)
    try:
        register.add_photo(plant_id, name, photos.taken_on(data).isoformat())
    except BaseException:
        photos.delete(name)
        raise
    return answer(added=name)


async def api_photo_top(request: Request):
    register.top_photo(request.path_params["id"], request.path_params["file"])
    return answer()


async def api_photo_remove(request: Request):
    register.remove_photo(request.path_params["id"], request.path_params["file"])
    photos.delete(request.path_params["file"])
    return answer()


async def read_photos(request: Request) -> list[bytes]:
    """The photos of a check: the body is one after the other, and ?sizes= says where to cut."""
    try:
        sizes = [int(n) for n in request.query_params.get("sizes", "").split(",") if n]
    except ValueError:
        sizes = [-1]
    body = await read_body(request, MAX_PHOTO * 2)
    if any(n <= 0 for n in sizes) or sum(sizes) != len(body):
        raise HTTPException(400, "The photos didn't come through completely. Try again.")
    return [body[sum(sizes[:i]) : sum(sizes[: i + 1])] for i in range(len(sizes))]


async def api_check_start(request: Request):
    """Start recognising a plant."""
    query = request.query_params
    blobs = await read_photos(request)
    if query.get("plant"):  # also look at the photo the plant has now
        current = register.photo_of(query["plant"])
        if current and (photos.PHOTO_DIR / current).is_file():
            blobs.insert(0, (photos.PHOTO_DIR / current).read_bytes())
    place = register.place_for_check(query.get("place", ""))
    return JSONResponse({"check": await run_in_threadpool(checks.start, blobs, query.get("known", "").strip()[:120], place)})


async def api_check_get(request: Request):
    return JSONResponse(checks.get(request.path_params["id"]))


async def api_health_start(request: Request):
    query, plant_id = request.query_params, request.path_params["id"]
    register.require_plant(plant_id)
    blobs = await read_photos(request)
    check = await run_in_threadpool(health.start, plant_id, blobs, query.get("soil", ""), query.get("note", ""))
    return JSONResponse({"check": check})


async def api_health_reply(request: Request):
    return JSONResponse({"check": health.reply(request.path_params["id"], (await read_json(request)).get("answer"))})


async def api_health_forget(request: Request):
    checks.forget(request.path_params["id"])
    return answer()


async def api_health_save(request: Request):
    await run_in_threadpool(health.save, request.path_params["id"], await read_json(request))
    return answer()


async def api_health_change(request: Request):
    health.change(request.path_params["id"], request.path_params["check"], await read_json(request))
    return answer()


async def api_health_history(request: Request):
    return JSONResponse({"checks": health.history(request.path_params["id"])})


# --- Reminders and holidays --------------------------------------------------


def reminder_page() -> dict:
    settings = register.settings()
    out = {k: settings.get(k, "") for k in (*reminders.CHOICES, "holiday_from", "holiday_until", "test_pressed")}
    out |= {"running_in_ha": config.RUNNING_IN_HA, "listening": ha.connected, "phones": [], "people": [], "problem": ""}
    if config.RUNNING_IN_HA:
        try:
            out |= ha.choices()
        except ha.Unreachable as exc:
            out["problem"] = str(exc)
    planned = holiday.dates()
    out["visits"] = holiday.visits(*planned) if planned else []
    out["list_text"] = holiday.as_text(*planned) if planned else ""
    out["preview"] = reminders.preview(date.today())
    return out


async def reminder_answer() -> JSONResponse:
    return JSONResponse(await run_in_threadpool(reminder_page))


async def api_reminders(request: Request):
    return await reminder_answer()


async def api_reminders_save(request: Request):
    data = await read_json(request)
    await run_in_threadpool(reminders.choose, data)
    return await reminder_answer()


async def api_reminders_test(request: Request):
    await run_in_threadpool(reminders.test, (await read_json(request)).get("other") is True)
    return await reminder_answer()


async def api_reminders_try(request: Request):
    data = await read_json(request)
    await run_in_threadpool(reminders.try_button, data)
    return await reminder_answer()


async def api_holiday_save(request: Request):
    holiday.save(await read_json(request))
    return await reminder_answer()


async def api_holiday_finish(request: Request):
    holiday.finish((await read_json(request)).get("watered") is True)
    return await reminder_answer()


async def api_holiday_list(request: Request):
    planned = holiday.dates()
    if not planned:
        raise HTTPException(404, "Fill in the days first.")
    page = await run_in_threadpool(holiday.as_page, *planned)
    return HTMLResponse(page, headers={"Content-Disposition": 'attachment; filename="plants-to-water.html"'})


async def api_copy_save(request: Request):
    data = await run_in_threadpool(copies.save)
    name = f"plants-copy-{date.today().isoformat()}.zip"
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


async def api_copy_load(request: Request):
    await run_in_threadpool(copies.load, await read_body(request, MAX_COPY))
    return answer()


async def problem(request: Request, exc: Exception):
    return JSONResponse({"error": str(exc)}, status_code=400)


async def not_found(request: Request, exc: Exception):
    return JSONResponse({"error": "That isn't on the list any more. Reload the page."}, status_code=404)


async def http_error(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
    return Response(exc.detail, status_code=exc.status_code)


async def server_error(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse({"error": "Something broke on the server. Check the app's log."}, status_code=500)


class IngressOnly:
    """Under the Supervisor, accept requests only from the Ingress proxy."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and config.INGRESS_ONLY:
            client = (scope.get("client") or ("", 0))[0]
            if client != config.INGRESS_PROXY_IP:
                await Response("Open Plants from the Home Assistant sidebar.", 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


class SameSiteOnly:
    """Another website open in the browser can't change the list behind the user's back."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD"):
            if dict(scope["headers"]).get(b"sec-fetch-site") == b"cross-site":
                await JSONResponse({"error": "Open Plants itself to make changes."}, 403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def post(path: str, endpoint) -> Route:
    return Route(path, endpoint, methods=["POST"])


routes = [
    Route("/", index),
    Mount("/static", StaticFiles(directory=STATIC_DIR), name="static"),
    Mount("/photos", StaticFiles(directory=photos.PHOTO_DIR, check_dir=False), name="photos"),
    Mount("/thumbs", StaticFiles(directory=photos.THUMB_DIR, check_dir=False), name="thumbs"),
    Route("/api/meta", api_meta),
    Route("/api/register", api_register),
    post("/api/check", api_check),
    post("/api/places", api_place_add),
    post("/api/places/{id}", api_place_edit),
    post("/api/places/{id}/remove", api_place_remove),
    post("/api/plants", api_plant_add),
    post("/api/plants/{id}", api_plant_edit),
    post("/api/plants/{id}/remove", api_plant_remove),
    post("/api/plants/{id}/restore", api_plant_restore),
    post("/api/plants/{id}/photo", api_plant_photo),
    post("/api/plants/{id}/photos/{file}/top", api_photo_top),
    post("/api/plants/{id}/photos/{file}/remove", api_photo_remove),
    post("/api/plants/{id}/care/{job}", api_plant_care),
    post("/api/plants/{id}/damp", api_plant_damp),
    post("/api/plants/{id}/light", api_plant_light),
    Route("/api/plants/{id}/health", api_health_history, methods=["GET"]),
    post("/api/plants/{id}/health", api_health_save),
    post("/api/plants/{id}/health/start", api_health_start),
    post("/api/plants/{id}/health/forget", api_health_forget),
    post("/api/plants/{id}/health/{check}", api_health_change),
    post("/api/checks", api_check_start),
    Route("/api/checks/{id}", api_check_get),
    post("/api/checks/{id}/reply", api_health_reply),
    Route("/api/reminders", api_reminders, methods=["GET"]),
    post("/api/reminders", api_reminders_save),
    post("/api/reminders/test", api_reminders_test),
    post("/api/reminders/try", api_reminders_try),
    Route("/api/holiday", api_holiday_list, methods=["GET"]),
    post("/api/holiday", api_holiday_save),
    post("/api/holiday/finish", api_holiday_finish),
    Route("/api/copy", api_copy_save),
    post("/api/copy", api_copy_load),
]


@contextlib.asynccontextmanager
async def running(application):
    """The reminders run only inside Home Assistant. On the Legion the page shows them instead."""
    stop = reminders.start() if config.RUNNING_IN_HA else None
    yield
    if stop:
        stop.set()


def create_app() -> Starlette:
    logging.basicConfig(
        level=getattr(logging, str(config.OPTIONS.get("log_level", "info")).upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    register.init()
    photos.PHOTO_DIR.mkdir(exist_ok=True)
    photos.THUMB_DIR.mkdir(exist_ok=True)
    log.info("Plants %s ready", config.VERSION)
    application = Starlette(
        routes=routes,
        lifespan=running,
        exception_handlers={
            register.Problem: problem,
            photos.BadPhoto: problem,
            register.NotFound: not_found,
            HTTPException: http_error,
            Exception: server_error,
        },
    )
    application.add_middleware(SameSiteOnly)
    application.add_middleware(IngressOnly)
    return application


app = create_app()
