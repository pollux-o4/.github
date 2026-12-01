# pollux-o4/.github

개인 계정 저장소 공용 설정. 자체 `.github/ISSUE_TEMPLATE/`이 없는 저장소는 여기의 이슈 폼을 쓴다.

## 이슈 폼

- 원본: `issue-forms/catalog.yml` (질문 정의 + 폼 조합, 문구는 `{ko, en}`). `.github/ISSUE_TEMPLATE/`은 생성물이다.
- 언어: 이슈 폼은 언어마다 한 벌(`1-ko-*`, `2-en-*`)로 생성돼 선택 화면에서 언어·용도를 한 번에 고른다. 토론 폼(Discussions 카테고리별 한 파일)은 두 언어를 함께 적는다.
- 생성: `python3 issue-forms/build.py` · 검사: `--check` · 테스트: `python3 -m unittest discover -s issue-forms`
- 검증 규칙: 폼당 질문 5개 이하, 필수 질문 먼저, 번역 누락 금지, 필수 드롭다운 금지(GitHub이 첫 항목을 미리 고름), 선택 질문 라벨에 "(선택)"·"(optional)" 자동 표기.

### 프로젝트 전용 폼

GitHub은 저장소에 `ISSUE_TEMPLATE/`이 있으면 이곳 폼을 통째로 무시한다. 그래서 전용 질문이 필요한 저장소는 오버레이만 두고 같은 생성기로 만든다.

```yaml
# <프로젝트>/.github/issue-forms.yml
fields:
  data-loss:
    type: dropdown
    label: {ko: "데이터가 사라졌나요?", en: "Did you lose any data?"}
    options: [{ko: "아니요", en: "No"}, {ko: "네", en: "Yes"}]
forms:
  bug_report:
    insert_after: {what-happened: [data-loss]}   # remove: [<id>] 로 빼기
output:                                          # 필수. 생성 위치는 여기에만 적는다
  issues: .github/ISSUE_TEMPLATE
  discussions: .github/DISCUSSION_TEMPLATE       # Discussions를 쓰는 저장소만
```

병합 규칙: 딕셔너리는 깊은 병합, 리스트(`contact_links`, `options` 등)는 공용 값과 합치지 않고 통째로 교체한다.

```bash
python3 <이 저장소>/issue-forms/build.py --overlay .github/issue-forms.yml   # 프로젝트 루트에서 실행
```

프로젝트 CI는 재사용 워크플로를 호출한다. 공용 원본이 바뀌면 주간 실행에서 재생성 누락을 잡는다.

```yaml
# <프로젝트>/.github/workflows/issue-forms.yml
name: issue-forms
on:
  push: {paths: [".github/issue-forms.yml", ".github/ISSUE_TEMPLATE/**", ".github/DISCUSSION_TEMPLATE/**"]}
  pull_request: {paths: [".github/issue-forms.yml", ".github/ISSUE_TEMPLATE/**", ".github/DISCUSSION_TEMPLATE/**"]}
  schedule: [{cron: "0 0 * * 1"}]
  workflow_dispatch:
jobs:
  check:
    uses: pollux-o4/.github/.github/workflows/issue-forms-check.yml@main
```
