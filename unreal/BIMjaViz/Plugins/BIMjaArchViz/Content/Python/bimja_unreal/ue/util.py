"""Small helpers shared by the editor modules."""
import time
import traceback

import unreal

TAG = "BIMja"


def log(msg):
    unreal.log(f"[BIMja] {msg}")


def warn(msg):
    unreal.log_warning(f"[BIMja] {msg}")


def actors_sub():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def level_sub():
    return unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)


def asset_tools():
    return unreal.AssetToolsHelpers.get_asset_tools()


def setp(obj, name, value):
    """set_editor_property that reports which property failed instead of a bare exception."""
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as e:  # property names drift between engine versions
        warn(f"could not set {type(obj).__name__}.{name}: {e}")
        return False


def vec(v):
    return unreal.Vector(float(v[0]), float(v[1]), float(v[2]))


def rot(r):
    return unreal.Rotator(roll=float(r.get("roll", 0)), pitch=float(r.get("pitch", 0)), yaw=float(r.get("yaw", 0)))


def tagged(actor, tag):
    return any(str(t) == tag for t in actor.tags)


def add_tag(actor, tag):
    tags = list(actor.tags)
    for t in (TAG, tag):
        if t not in [str(x) for x in tags]:
            tags.append(unreal.Name(t))
    actor.set_editor_property("tags", tags)


def destroy_tagged(tag):
    sub, n = actors_sub(), 0
    for a in sub.get_all_level_actors():
        if tagged(a, tag):
            sub.destroy_actor(a)
            n += 1
    return n


def spawn(cls, location=(0, 0, 0), rotation=None, label=None, tag=None, folder="BIMja"):
    a = actors_sub().spawn_actor_from_class(cls, vec(location), rot(rotation or {}))
    if a is None:
        raise RuntimeError(f"could not spawn {cls.__name__}")
    if label:
        a.set_actor_label(label)
    if tag:
        add_tag(a, tag)
    if folder:
        a.set_folder_path(unreal.Name(folder))
    return a


def bounds_of(actor):
    origin, extent = actor.get_actor_bounds(False)
    return {"min": [origin.x - extent.x, origin.y - extent.y, origin.z - extent.z],
            "max": [origin.x + extent.x, origin.y + extent.y, origin.z + extent.z]}


def ensure_folder(path):
    if not unreal.EditorAssetLibrary.does_directory_exist(path):
        unreal.EditorAssetLibrary.make_directory(path)


# ---- deferred jobs -------------------------------------------------------------------
# MCP clients time out long calls (Claude Code at about two minutes), and importing a large
# Datasmith file takes longer. A deferred job returns at once with an id; its stages run on
# later editor ticks. While a stage runs, the editor (and its MCP server) is busy, so a status
# call simply waits until the stage finishes.

JOBS = {}
_queue = []
_tick_handle = None


def _tick(_dt):
    global _tick_handle
    if not _queue:
        unreal.unregister_slate_post_tick_callback(_tick_handle)
        _tick_handle = None
        return
    job_id, stages = _queue[0]
    job = JOBS[job_id]
    if not stages:
        _queue.pop(0)
        job["state"] = "failed" if job.get("error") else "done"
        job["finished"] = time.time()
        return
    name, fn = stages.pop(0)
    job["current"] = name
    t0 = time.time()
    try:
        result = fn(job)
        job["stages"].append({"stage": name, "ok": True, "seconds": round(time.time() - t0, 1), "result": result})
        log(f"job {job_id}: {name} done in {time.time() - t0:.1f} s")
    except Exception as e:
        job["stages"].append({"stage": name, "ok": False, "seconds": round(time.time() - t0, 1), "error": str(e)})
        job["error"] = f"{name}: {e}"
        job["traceback"] = traceback.format_exc()[-2000:]
        warn(f"job {job_id}: {name} failed: {e}")
        stages.clear()
    job["current"] = None


def run_deferred(kind, stages, context=None):
    """stages: list of (name, fn(job) -> result). Returns the job id."""
    global _tick_handle
    job_id = f"{kind}-{int(time.time())}-{len(JOBS) + 1}"
    JOBS[job_id] = {"id": job_id, "kind": kind, "state": "running", "started": time.time(),
                    "planned": [n for n, _ in stages], "stages": [], "current": None,
                    "context": context or {}}
    _queue.append((job_id, list(stages)))
    if _tick_handle is None:
        _tick_handle = unreal.register_slate_post_tick_callback(_tick)
    return job_id


def job_status(job_id=None):
    if job_id:
        job = JOBS.get(job_id)
        if not job:
            raise ValueError(f"no job {job_id}")
        return {k: v for k, v in job.items() if k != "traceback" or job.get("error")}
    return [{"id": j["id"], "kind": j["kind"], "state": j["state"], "current": j["current"]} for j in JOBS.values()]
