# pollux-o4/.github

개인 계정 저장소 공용 설정. 자체 `.github/ISSUE_TEMPLATE/`이 없는 저장소는 여기의 이슈 폼을 쓴다.

## 이슈 폼

- 원본: `issue-forms/catalog.yml` (질문 정의 + 폼 조합). `.github/ISSUE_TEMPLATE/`은 생성물이다.
- 생성: `python3 issue-forms/build.py` · 검사: `--check` · 테스트: `python3 -m unittest discover -s issue-forms`
- 검증 규칙: 폼당 질문 5개 이하, 필수 질문 먼저, 선택 질문 라벨에 "(선택)" 자동 표기.

### 프로젝트 전용 폼

GitHub은 저장소에 `ISSUE_TEMPLATE/`이 있으면 이곳 폼을 통째로 무시한다. 그래서 전용 질문이 필요한 저장소는 오버레이만 두고 같은 생성기로 만든다.

```yaml
# <프로젝트>/.github/issue-forms.yml
fields:
  data-loss: {type: dropdown, label: 데이터가 사라졌나요?, options: [아니요, 네], required: true}
forms:
  bug_report:
    insert_after: {what-happened: [data-loss]}   # remove: [<id>] 로 빼기
```

```bash
python3 <이 저장소>/issue-forms/build.py --overlay .github/issue-forms.yml --out .github/ISSUE_TEMPLATE
```

프로젝트 CI에서 이 저장소를 받아 `--check`를 돌리면 공용 원본이 바뀌었을 때 재생성 누락을 잡는다.
