"""把 agents/workflow.yaml 实例化成项目的 runs/dag.json,并按系统开关与索引产物更新它。

节点状态由主创在执行中写入;本模块只建节点、裁定条件(skipped)和展开模板(expanded),
从不改动已经开工的节点。
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from . import ENGINES, ROOT, SCALES, SYSTEMS, GameError, project_settings, read_json, write_json

WORKFLOW = ROOT / "agents" / "workflow.yaml"
UNTOUCHED = {"pending", "blocked", "template"}
# 扇出维度 → (索引文件, 列表键)
DIMENSIONS = {"chapter_batch": ("story/chapter_manifest.json", "batches"),
              "character": ("bible/characters/index.json", "characters"),
              "scene": ("bible/scenes/index.json", "scenes"),
              "level": ("game/systems/level_system.json", "levels")}


def load_workflow() -> dict:
    import yaml
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _flatten(wf: dict):
    """逐个产出 (phase, task, depends_on);没写 depends_on 的节点继承所属阶段的依赖。"""
    for ph in wf["phases"]:
        for t in ph["tasks"]:
            deps = t.get("depends_on")
            yield ph, t, list(ph.get("depends_on") or []) if deps is None else list(deps)


def _verdict(tokens, cfg: dict, systems: dict | None, engine: str | None) -> tuple[bool | None, str]:
    """(True 成立 / False 不成立 / None 待定, 不成立的原因)。"""
    pending = False
    for tok in tokens or []:
        kind, _, name = str(tok).partition(":")
        if kind == "novel":
            if cfg["source"] != "novel":
                return False, "项目没有导入小说或世界观"
        elif kind in SCALES:
            if SCALES.index(cfg["scale"]) < SCALES.index(kind):
                return False, f"项目规模为 {cfg['scale']}"
        elif kind == "system":
            if systems is None:
                pending = True
            elif not systems.get(name):
                return False, f"玩法系统 {name} 未启用"
        elif kind == "engine":
            if engine not in ENGINES:
                pending = True
            elif engine != name:
                return False, f"渲染引擎为 {engine}"
        else:
            raise GameError(f"workflow.yaml 里有未知条件:{tok}")
    return (None if pending else True), ""


def read_systems(base: Path) -> dict | None:
    doc = read_json(base / "game/systems/architecture.json")
    if doc is None:
        return None
    raw = doc.get("systems") if isinstance(doc, dict) else None
    if not isinstance(raw, dict):
        raise GameError("game/systems/architecture.json 缺少 systems 开关表")
    unknown = sorted(set(raw) - set(SYSTEMS))
    missing = sorted(set(SYSTEMS) - set(raw))
    wrong = sorted(k for k, v in raw.items() if not isinstance(v, bool))
    if unknown or missing or wrong:
        parts = [f"{label}:{', '.join(v)}" for label, v in (("未知", unknown), ("缺少", missing), ("须为 true/false", wrong)) if v]
        raise GameError("architecture.json#systems 不完整(" + ";".join(parts) + ")")
    return raw


def _engine(base: Path, cfg: dict) -> str | None:
    meta = read_json(base / "game/app/game.json", {}) or {}
    if isinstance(meta, dict) and meta.get("engine") in ENGINES:
        return meta["engine"]
    if cfg["engine"] in ENGINES:
        return cfg["engine"]
    contract = read_json(base / "game/tech/data_contract.json", {})
    return contract.get("engine") if isinstance(contract, dict) else None


def build(slug: str, cfg: dict) -> dict:
    from . import engines
    nodes = []
    for ph, t, deps in _flatten(load_workflow()):
        ok, why = _verdict(t.get("when"), cfg, None, cfg["engine"])
        node = {"id": t["id"], "phase": ph["id"], "agent": t.get("agent"),
                "state": "skipped" if ok is False else "pending", "depends_on": deps,
                "human": bool(t.get("human")), "run_id": None, "outputs": [engines.map_path(p, cfg["engine"]) for p in t.get("outputs") or []], "note": ""}
        if t.get("gate"):
            node["gate"] = True
        for k in ("checkpoint", "validation", "when"):
            if t.get(k):
                node[k] = t[k]
        if t.get("for_each"):
            node["for_each"] = t["for_each"]
        if ok is False:
            node["skip_reason"] = why
        elif ok is None:
            node["note"] = "条件待定:玩法系统定稿后由 dag apply-systems 裁定"
        nodes.append(node)
    return {"project": slug, "workflow_version": 1, "project_type": cfg.get("type", "web-game"), "generated_by": "code/game.py dag init",
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"), "settings": cfg, "nodes": nodes}


def _path(base: Path) -> Path:
    return base / "runs" / "dag.json"


def _load(base: Path) -> dict:
    doc = read_json(_path(base))
    if not isinstance(doc, dict) or not isinstance(doc.get("nodes"), list):
        raise GameError("还没有 runs/dag.json,先运行 dag init")
    return doc


def _save(base: Path, doc: dict) -> None:
    from services.runtime.dagcheck import validate
    errors, _ = validate(doc)
    if errors:
        raise GameError("DAG 校验不通过,未写入:" + ";".join(errors[:5]))
    write_json(_path(base), doc)


def _locked(base: Path):
    from modules import file_lock
    (base / "runs").mkdir(parents=True, exist_ok=True)
    return file_lock.locked(base / "runs" / ".dag.lock")


def init(slug: str, base: Path, force: bool = False) -> dict:
    with _locked(base):
        old = read_json(_path(base))
        if old is not None:
            started = [n["id"] for n in old.get("nodes", []) if n.get("state") not in UNTOUCHED | {"skipped"}]
            if started:
                raise GameError(f"runs/dag.json 已有 {len(started)} 个开工节点,不能重建")
            if not force:
                raise GameError("runs/dag.json 已存在;确认要重建时加 --force")
        cfg = project_settings(base)
        from . import engines
        if engines.engine(base) in engines.NATIVE:
            cfg = {**cfg, "engine": engines.engine(base)}
        cfg = {**cfg, "type": engines.project_type(base)}
        doc = build(slug, cfg)
        _save(base, doc)
    return summary(doc)


def apply_conditions(base: Path) -> dict:
    """系统或引擎定稿后重新裁定条件。启用的恢复 pending,停用的置 skipped;已开工的不动并在结果里列出。"""
    with _locked(base):
        doc = _load(base)
        cfg, systems = project_settings(base), read_systems(base)
        if systems is None:
            raise GameError("还没有 game/systems/architecture.json")
        engine, kept = _engine(base, cfg), []
        doc["settings"] = {**cfg, "engine": engine or cfg["engine"], "type": doc["project_type"]}
        from . import engines
        for n in doc["nodes"]:
            # Engine can be changed before scaffold. Remap only untouched outputs,
            # keeping all already-started contracts intact.
            if n["state"] in UNTOUCHED | {"skipped"} and engine in ENGINES:
                n["outputs"] = [engines.map_path(engines.unmap_path(p), engine)
                                for p in n.get("outputs", [])]
            if not n.get("when"):
                continue
            ok, why = _verdict(n["when"], cfg, systems, engine)
            if ok is False and n["state"] != "skipped":
                if n["state"] not in UNTOUCHED:
                    kept.append(n["id"])
                    continue
                n.update(state="skipped", skip_reason=why, note="")
            elif ok and n["state"] == "skipped" and n.get("skip_reason"):
                n.update(state="pending", note="")
                n.pop("skip_reason", None)
            elif ok and n["state"] == "pending":
                n["note"] = "" if str(n.get("note", "")).startswith("条件待定") else n.get("note", "")
        _save(base, doc)
    return {**summary(doc), "kept_started": kept}


def _instances(base: Path, dim: str) -> list[str]:
    rel, key = DIMENSIONS[dim]
    doc = read_json(base / rel)
    if doc is None:
        raise GameError(f"还没有 {rel},不能展开 {dim}")
    rows = doc.get(key) if isinstance(doc, dict) else doc
    if isinstance(rows, dict):
        rows = [{"id": k} for k in rows]
    ids = []
    for i, r in enumerate(rows or [], 1):
        rid = (r.get("id") or r.get("batch_id")) if isinstance(r, dict) else r
        if not rid and dim == "chapter_batch":
            rid = f"b{i:02d}"
        rid = str(rid or "")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_\-]*", rid):
            raise GameError(f"{rel} 第 {i} 条的 id 不合法:{rid!r}")
        if rid not in ids:
            ids.append(rid)
    if not ids:
        raise GameError(f"{rel} 里没有可展开的条目")
    return ids


def expand(base: Path, dim: str) -> dict:
    """把 for_each=<dim> 的模板节点换成逐实例节点;同维度依赖接到同一实例,其他下游接到全部实例。"""
    if dim not in DIMENSIONS:
        raise GameError(f"未知维度:{dim}(可用:{', '.join(DIMENSIONS)})")
    with _locked(base):
        doc = _load(base)
        if dim == "level" and project_settings(base)["scale"] == "small":
            return {**summary(doc), "expanded": [], "note": "小游戏不按关卡展开:一个节点做完全部关卡"}
        ids = _instances(base, dim)
        targets = [n for n in doc["nodes"] if n.get("for_each") == dim and n["state"] in UNTOUCHED]
        names = {n["id"] for n in targets}
        out = []
        for n in doc["nodes"]:
            if n["id"] not in names:
                deps = []
                for d in n.get("depends_on") or []:
                    deps += [f"{d}-{i}" for i in ids] if d in names else [d]
                out.append({**n, "depends_on": deps})
                continue
            out.append({**n, "state": "expanded", "note": f"已展开为 {len(ids)} 个节点"})
            for i in ids:
                inst = {**n, "id": f"{n['id']}-{i}", "state": "pending", "expanded_from": n["id"], "for_each_instance": i,
                        "outputs": [o.replace("{id}", i) for o in n.get("outputs") or []],
                        "depends_on": [f"{d}-{i}" if d in names else d for d in n.get("depends_on") or []]}
                inst.pop("for_each", None)
                out.append(inst)
        doc["nodes"] = out
        _save(base, doc)
    return {**summary(doc), "expanded": sorted(names), "instances": ids}


def summary(doc: dict) -> dict:
    count: dict[str, int] = {}
    for n in doc["nodes"]:
        count[n["state"]] = count.get(n["state"], 0) + 1
    return {"nodes": len(doc["nodes"]), "states": count}
