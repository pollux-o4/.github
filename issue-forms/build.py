#!/usr/bin/env python3
"""이슈·토론 폼 생성기: catalog(+ 프로젝트 오버레이) → 병합 → 검증 → 언어별 렌더링 → 동기화.

    python3 build.py                                   # 공용 기본 폼 생성(catalog의 output)
    python3 build.py --overlay .github/issue-forms.yml # 프로젝트 폼 생성(오버레이의 output, 현재 폴더 기준)
    python3 build.py ... --check                       # 생성물이 원본과 어긋나면 실패

오버레이 문법(전부 선택):
    fields: {<id>: <질문>}                         질문 추가·덮어쓰기(딕셔너리는 깊은 병합)
    forms | discussions: {<이름>: {insert_after: {<기준 id>: [<id>...]}, remove: [<id>...], ...}}
    config: {...}
    output: {issues: <폴더>, discussions: <폴더>}   필수. discussions는 Discussions를 쓸 때만
딕셔너리는 깊은 병합, 리스트(contact_links·options 등)는 통째로 교체된다.
문구는 문자열 또는 {<언어>: 문자열}. 이슈 폼은 언어마다 한 파일, 토론 폼은 언어를 함께 적은 한 파일이 된다.
"""
from __future__ import annotations

import argparse
import copy
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CATALOG = HERE / "catalog.yml"
HEADER = "# 생성 파일: 직접 고치지 말고 issue-forms 원본을 고친 뒤 build.py를 실행하세요.\n"
FIELD_TYPES = {"textarea", "input", "dropdown", "checkboxes"}
FORM_SECTIONS = ("forms", "discussions")
LIST_OPS = {"insert_after", "remove"}
ISSUE_META = ("name", "description", "title", "labels")
DISCUSSION_META = ("title", "labels")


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


def merge_form(name: str, base: dict, form_over: dict) -> dict:
    anchors = set(form_over.get("insert_after", {})) | set(form_over.get("remove", []))
    missing = anchors - set(base["fields"])
    if missing:
        raise FormError(f"{name}: 기준 질문 없음 {sorted(missing)}")
    meta = {k: v for k, v in form_over.items() if k not in LIST_OPS}
    merged = deep_merge(base, meta)
    if "fields" not in meta:
        merged["fields"] = apply_list_ops(base["fields"], form_over)
    return merged


def outputs(catalog: dict, overlay: dict | None) -> dict[str, Path]:
    """출력 폴더: 선언한 파일의 저장소 기준. 오버레이는 공용 출력을 물려받지 않는다(공용 저장소에 쓰는 사고 방지)."""
    if overlay is None:
        declared, root = catalog["output"], HERE.parent
    elif overlay.get("output", {}).get("issues"):
        declared, root = overlay["output"], Path.cwd()
    else:
        raise FormError("오버레이에 output.issues 필요")
    return {kind: root / path for kind, path in declared.items()}


def resolve(catalog: dict, overlay: dict | None) -> dict:
    overlay = overlay or {}
    spec = deep_merge(catalog, {k: v for k, v in overlay.items() if k not in (*FORM_SECTIONS, "output")})
    for section in FORM_SECTIONS:
        spec.setdefault(section, {})
        for name, form_over in (overlay.get(section) or {}).items():
            base = spec[section].get(name, {"fields": []})
            spec[section][name] = merge_form(name, base, form_over)
    return spec


# 2. 언어 ---------------------------------------------------------------
def localize(node, locale: str | None, locales: list[str], sep: str):
    """{<언어>: 문자열} 노드를 locale 문구로 바꾼다. locale이 None이면 모든 언어를 이어 적는다."""
    if isinstance(node, dict):
        keys = set(node)
        if keys and keys <= set(locales):
            if keys != set(locales):
                raise FormError(f"번역 누락 {sorted(set(locales) - keys)}: {node}")
            if locale:
                return node[locale]
            texts = [node[lang] for lang in locales]
            return ("\n" if any("\n" in t for t in texts) else sep).join(texts)
        return {k: localize(v, locale, locales, sep) for k, v in node.items()}
    if isinstance(node, list):
        return [localize(v, locale, locales, sep) for v in node]
    return node


def localized(spec: dict, locale: str | None) -> dict:
    rules = spec["rules"]
    return localize(spec, locale, rules["locales"], rules["bilingual_separator"])


# 3. 검증 (사람 검토 대신 실패하는 검사) ------------------------------------
def validate(spec: dict) -> None:
    for locale in [*spec["rules"]["locales"], None]:
        localized(spec, locale)  # 번역 누락 검사
    fields, limit = spec["fields"], spec["rules"]["max_questions"]
    for fid, f in fields.items():
        if f.get("type") not in FIELD_TYPES:
            raise FormError(f"{fid}: 알 수 없는 type {f.get('type')!r}")
        if f["type"] in ("dropdown", "checkboxes") and not f.get("options"):
            raise FormError(f"{fid}: {f['type']}에 options 필요")
        if f["type"] == "dropdown" and f.get("required"):  # GitHub이 첫 항목을 미리 골라 미응답이 오답으로 접수된다
            raise FormError(f"{fid}: dropdown은 필수로 둘 수 없다(첫 항목 자동 선택)")
    for section in FORM_SECTIONS:
        for name, form in spec[section].items():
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


# 4. 렌더링 (localized spec → GitHub 폼 문서) ------------------------------
def render_field(fid: str, f: dict, marker: str) -> dict:
    attrs = {k: v for k, v in f.items() if k not in ("type", "required")}
    item = {"type": f["type"], "id": fid, "attributes": attrs}
    if f["type"] == "checkboxes":  # GitHub은 체크박스 필수 여부를 항목별로 받는다
        attrs["options"] = [{**o, "required": True} if f.get("required") else o for o in f["options"]]
    elif f.get("required"):
        item["validations"] = {"required": True}
    if not f.get("required"):
        attrs["label"] = f"{attrs['label']} ({marker})"
    return item


def render_form(form: dict, spec: dict, meta_keys: tuple[str, ...]) -> dict:
    marker = spec["rules"]["optional_marker"]
    body = [{"type": "markdown", "attributes": {"value": form["intro"]}}] if form.get("intro") else []
    body += [render_field(i, spec["fields"][i], marker) for i in form["fields"]]
    return {**{k: form[k] for k in meta_keys if k in form}, "body": body}


def render(spec: dict) -> dict[str, dict[str, dict]]:
    """출력 종류별 {파일명: 문서}. 이슈 폼 파일명 앞 번호가 선택 화면의 언어 순서가 된다."""
    issues: dict[str, dict] = {}
    for order, locale in enumerate(spec["rules"]["locales"], 1):
        loc = localized(spec, locale)
        for name, form in loc["forms"].items():
            issues[f"{order}-{locale}-{name}.yml"] = render_form(form, loc, ISSUE_META)
    both = localized(spec, None)
    issues["config.yml"] = both["config"]
    discussions = {f"{slug}.yml": render_form(form, both, DISCUSSION_META) for slug, form in both["discussions"].items()}
    return {"issues": issues, "discussions": discussions}


def dump(doc: dict) -> str:
    return HEADER + yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=1000)


# 5. 동기화 (출력 폴더는 생성기 소유) ----------------------------------------
def sync(files: dict[str, dict], out: Path, check: bool) -> list[str]:
    wanted = {name: dump(doc) for name, doc in files.items()}
    existing = {p.name for p in out.glob("*.yml")} if out.is_dir() else set()
    stale = sorted(existing - wanted.keys())
    drift = [n for n, text in wanted.items() if not (out / n).is_file() or (out / n).read_text() != text] + stale
    if not check:
        out.mkdir(parents=True, exist_ok=True)
        for name in stale:
            (out / name).unlink()
        for name, text in wanted.items():
            if name in drift:
                (out / name).write_text(text)
    return drift


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--overlay", type=Path)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    catalog, overlay = load(CATALOG), load(args.overlay) if args.overlay else None
    try:
        dirs = outputs(catalog, overlay)
        spec = resolve(catalog, overlay)
        validate(spec)
        rendered = render(spec)
    except FormError as e:
        print(f"이슈 폼 오류: {e}", file=sys.stderr)
        return 1
    targets = [(rendered[kind], out) for kind, out in dirs.items()]
    drift = [f"{out}/{n}" for files, out in targets for n in sync(files, out, args.check)]
    if args.check and drift:
        print(f"폼이 원본과 다름: {drift} → build.py를 실행하세요.", file=sys.stderr)
        return 1
    print(f"{'확인' if args.check else '생성'} 완료: {', '.join(str(o) for _, o in targets)} ({len(drift)}개 변경)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
