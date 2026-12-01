#!/usr/bin/env python3
"""이슈 폼 생성기: catalog(+ 프로젝트 오버레이) → 검증 → GitHub Issue Form YAML.

    python3 build.py                                   # 공용 기본 폼 생성
    python3 build.py --overlay .github/issue-forms.yml --out .github/ISSUE_TEMPLATE
    python3 build.py ... --check                       # 생성물이 원본과 어긋나면 실패

오버레이 문법(전부 선택):
    fields: {<id>: <질문>}                 질문 추가·덮어쓰기(딕셔너리는 깊은 병합)
    forms:  {<form>: {insert_after: {<기준 id>: [<id>...]}, remove: [<id>...], ...}}
    config: {...}
"""
from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CATALOG = HERE / "catalog.yml"
DEFAULT_OUT = HERE.parent / ".github" / "ISSUE_TEMPLATE"
HEADER = "# 생성 파일: 직접 고치지 말고 issue-forms 원본을 고친 뒤 build.py를 실행하세요.\n"
FIELD_TYPES = {"textarea", "input", "dropdown", "checkboxes"}
LIST_OPS = {"insert_after", "remove"}


class FormError(ValueError):
    pass


# 1. 병합 ---------------------------------------------------------------
def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def apply_list_ops(ids: list[str], form: dict) -> list[str]:
    removed = set(form.get("remove", []))
    result: list[str] = []
    for fid in ids:
        if fid not in removed:
            result.append(fid)
        result.extend(form.get("insert_after", {}).get(fid, []))
    return result


def resolve(catalog: dict, overlay: dict | None) -> dict:
    overlay = overlay or {}
    spec = deep_merge(catalog, {k: v for k, v in overlay.items() if k != "forms"})
    for name, form_over in (overlay.get("forms") or {}).items():
        base = spec["forms"].get(name, {"fields": []})
        anchors = set(form_over.get("insert_after", {})) | set(form_over.get("remove", []))
        missing = anchors - set(base["fields"])
        if missing:
            raise FormError(f"{name}: 기준 질문 없음 {sorted(missing)}")
        meta = {k: v for k, v in form_over.items() if k not in LIST_OPS}
        merged = deep_merge(base, meta)
        if "fields" not in meta:
            merged["fields"] = apply_list_ops(base["fields"], form_over)
        spec["forms"][name] = merged
    return spec


# 2. 검증 (사람 검토 대신 실패하는 검사) ------------------------------------
def validate(spec: dict) -> None:
    fields, limit = spec["fields"], spec["rules"]["max_questions"]
    for fid, f in fields.items():
        if f.get("type") not in FIELD_TYPES:
            raise FormError(f"{fid}: 알 수 없는 type {f.get('type')!r}")
        if f["type"] in ("dropdown", "checkboxes") and not f.get("options"):
            raise FormError(f"{fid}: {f['type']}에 options 필요")
    for name, form in spec["forms"].items():
        ids = form["fields"]
        unknown = [i for i in ids if i not in fields]
        if unknown:
            raise FormError(f"{name}: 정의되지 않은 질문 {unknown}")
        if len(ids) != len(set(ids)):
            raise FormError(f"{name}: 중복 질문")
        if len(ids) > limit:
            raise FormError(f"{name}: 질문 {len(ids)}개 > 상한 {limit}")
        flags = [bool(fields[i].get("required")) for i in ids]
        if flags != sorted(flags, reverse=True):
            raise FormError(f"{name}: 필수 질문은 선택 질문보다 앞에 둔다")


# 3. 렌더링 ---------------------------------------------------------------
def render_field(fid: str, f: dict, suffix: str) -> dict:
    attrs = {k: v for k, v in f.items() if k not in ("type", "required")}
    if not f.get("required"):
        attrs["label"] += suffix
    item = {"type": f["type"], "id": fid, "attributes": attrs}
    if f["type"] == "checkboxes":  # GitHub은 체크박스 필수 여부를 항목별로 받는다
        attrs["options"] = [{**o, "required": True} if f.get("required") else o for o in f["options"]]
    elif f.get("required"):
        item["validations"] = {"required": True}
    return item


def render(spec: dict) -> dict[str, dict]:
    suffix = spec["rules"]["optional_suffix"]
    files: dict[str, dict] = {}
    for name, form in spec["forms"].items():
        body = [{"type": "markdown", "attributes": {"value": form["intro"]}}] if form.get("intro") else []
        body += [render_field(i, spec["fields"][i], suffix) for i in form["fields"]]
        meta = {k: form[k] for k in ("name", "description", "title", "labels") if k in form}
        files[f"{name}.yml"] = {**meta, "body": body}
    files["config.yml"] = spec["config"]
    return files


def dump(doc: dict) -> str:
    return HEADER + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=1000)


# 4. 출력 ---------------------------------------------------------------
def sync(files: dict[str, dict], out: Path, check: bool) -> list[str]:
    wanted = {name: dump(doc) for name, doc in files.items()}
    existing = {p.name for p in out.glob("*.yml")} if out.is_dir() else set()
    drift = [n for n, text in wanted.items() if not (out / n).is_file() or (out / n).read_text() != text]
    drift += sorted(existing - wanted.keys())
    if not check:
        out.mkdir(parents=True, exist_ok=True)
        for name in existing - wanted.keys():
            (out / name).unlink()
        for name in drift:
            if name in wanted:
                (out / name).write_text(wanted[name])
    return drift


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--overlay", type=Path)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        spec = resolve(load(CATALOG), load(args.overlay) if args.overlay else None)
        validate(spec)
    except FormError as e:
        print(f"이슈 폼 오류: {e}", file=sys.stderr)
        return 1
    drift = sync(render(spec), args.out, args.check)
    if args.check and drift:
        print(f"이슈 폼이 원본과 다름: {drift} → build.py를 실행하세요.", file=sys.stderr)
        return 1
    print(f"{'확인' if args.check else '생성'} 완료: {args.out} ({len(drift)}개 변경)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
