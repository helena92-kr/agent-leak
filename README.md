# 터널전용 누전 레이더 (agent-leak)

> 점검함에서 누전 신호가 들어오면 **어느 단위 구간인지 지목해 점검실이 바로 쓸 「조치 카드」와 「점검실 알림 초안」을 만들어 두고, 알림 발송·작업지시는 담당자 승인 뒤에만** 하는 개인 에이전트.
> 2026 LangChain Personal Agent Hackathon 제출용 구현입니다. **모든 데이터는 합성(가상 터널 T-01 · 점검함 B-01~B-12 · 구간 1~11)이며 실제 현장 자료가 아닙니다.**

- 실행: `make demo` 한 줄 (API 키 없이 동작)
- 테스트: `make test` (34개) · 채점: `make eval` — 정답표 11건 대비 판단 정확도 (기본·개인화 프로필 모두 **11/11**)
- 결과물: `outputs/조치카드.md`, `outputs/점검실_알림.md`, `runs/실행기록.md`(실모델 + LangSmith 공개 링크 15개), `runs/2026-12-18-approve-run-채점.md`
- 설명서: `docs/설명서.pdf` (A4 10쪽, 스크린샷 7컷·SVG 도해 2종) · 데모 영상: `docs/demo.mp4` (2:41, 1.92MB, 음성·자막) · 영상 대본: `docs/영상_대본.md` · 제출 메타: `submission.json`
- 제출 마감: 2026-12-22 20:00 (연장 반영)
- 고정 커밋: 태그 `v1.0-submission` (로컬 git 저장소. GitHub 푸시는 별도 확인 뒤 진행)

---

## 대표 화면

![대표 화면](docs/shots/shot-cover.png)

> 대표 화면. 왼쪽은 `make demo` 요약(스텁 실행), 오른쪽은 2026-12-18 실제 모델 실행의 e01 조치 카드와 점검실 알림 초안입니다. 모든 데이터는 합성(가상 터널 T-01)입니다.

| e01 조치 카드 | 점검실 알림 초안 |
| --- | --- |
| ![조치 카드 e01](docs/shots/shot-action-card-e01.png) | ![점검실 알림 초안](docs/shots/shot-notice-draft.png) |

| LangSmith 공개 trace (e01) | 개인화 비교 (e07) |
| --- | --- |
| ![LangSmith trace](docs/shots/shot-langsmith-trace.png) | ![개인화 비교](docs/shots/shot-profile-compare.png) |

![채점과 테스트](docs/shots/shot-eval-11.png)

---

## 1. 누구의 어떤 수고를 줄이나

전기·공무 담당자가 누전 신호를 받으면 지금은 이렇게 됩니다.

- "어느 점검함에서 왔지? 이건 몇 구간이지?" — 구간맵을 다시 펼쳐 본다.
- "이 구간, 최근에 손댄 데였나?" — 정비 이력을 뒤진다.
- "누구한테 뭐라고 알려야 하지?" — 점검실에 보낼 문장을 새로 쓴다.
- 통신이 끊긴 점검함은 "괜찮겠지" 하고 넘기거나, 반대로 추측해서 알린다.

이 에이전트는 그 시간을 **신호 한 건당 알림 초안 + 조치 카드 한 장**으로 바꿉니다. 대신할 수 없는 일(현장 안전조치·개폐기 조작)은 대신하지 않고 **'현장 몫'으로 갈라 넘깁니다.**

| 사용 전 | 사용 후 |
| --- | --- |
| 신호가 오면 구간맵·이력·절차서를 눈으로 확인한다 | `data/incoming_events.jsonl`이 떨어지고 **1순위 의심 구간과 조치 카드**를 받는다 |
| 같은 점검함의 반복 신호도 매번 본다 | 중복 대기 시간 안의 재수신은 **모델을 부르지 않고** 조용히 넘긴다 |
| 통신 두절을 짐작으로 넘긴다 | 추정하지 않고 **`unknown`("확인 불가")** 으로 남긴다 |
| 점검실에 보낼 말을 직접 쓴다 | 알림 초안까지 만들어 두고, 발송은 **담당자 승인 뒤에만** 일어난다 |

## 2. 어떻게 동작하나 (관문 구조)

```
점검함 신호(data/incoming_events.jsonl · 합성 11건)
        │
        ▼
[① 룰 레이어]  agent_leak/rules.py — LLM 호출 없음 (0회)
   · 형식 오류·중복 이벤트 ID        → 침묵   (e11)
   · 정기 시험 모드 신호              → 침묵   (e05)
   · 이미 종결된 구간의 지연 수신 신호 → 침묵   (e04 · 정비 이력의 종결 시각과 발생 시각 대조)
   · 같은 구간 중복 대기 시간 안 재수신 → 침묵   (e02)
        │ (위 4가지에 걸리면 여기서 끝. 모델 호출 0회, 외부 행동 0건)
        ▼
[② Deep Agents]  agent_leak/agent.py — deepagents.create_deep_agent
   읽기 도구 5개만 LLM이 자유롭게 부른다:
     read_events(최근 신호 이력) · read_section_map(구간맵) · read_maintenance_history(정비 이력)
     · read_safety_procedure(안전 절차서) · read_profile(담당·알림 규칙)
   맡는 일: 의심 구간을 단위 구간으로 좁히기(전원측 우선), 근거 원문 인용,
            통신 두절 → 확인 불가, 재수신 에스컬레이션, 정비·점검 기록 종결 반영,
            우선 확인 순서·현장 몫 체크리스트·알림 초안 작성
        │  판정 4종: notify | field_task | unknown | silent
        ▼
[③ 결과물]  agent_leak/render.py
   outputs/조치카드.md   — 이상 신호 · 의심 구간(1순위) · 근거 문장 그대로 인용 · 우선 확인 순서 · 현장 몫 체크리스트
   outputs/점검실_알림.md — 점검실이 바로 보낼 수 있는 짧은 알림 초안
        │
        ▼
[④ 승인 게이트]  interrupt_on={"send_inspection_notice", "create_work_order"} + MemorySaver
   도구를 부르면 여기서 멈춘다 → approve 면 1건 실행 / reject 면 0건 + 보류 기록(outputs/보류.jsonl)
        │
        ▼
[⑤ 도구 내 재검증]  agent_leak/tools.py
   승인을 통과해도 도구 안에서 한 번 더 막는다:
   원본 신호 이벤트·의심 구간이 실재하는가 / 같은 이벤트로 이미 보내지 않았는가 /
   '조작 완료'처럼 원격 조작·안전조치를 마쳤다고 주장하지 않는가
        │
        ▼
[⑥ 기록]  runs/*.json — 입력·단계·근거·도구 호출·판정·승인/거절·최종 행동, LangSmith trace
```

- **원격 차단기 조작 도구는 아예 없습니다.** LLM이 부를 수 있는 도구는 읽기 5개 + 승인 게이트가 걸린 2개뿐입니다(의도적 설계).
- 현장 몫(전원 차단·무전압 확인·개폐기 조작)은 조치 카드의 체크리스트로 분리되고, 에이전트는 실행하지 않습니다.

## 3. 심사 요건 대응

| 최소 구현 요건 | 구현 위치 |
| --- | --- |
| 사용자 — 대상·목표·선호 | `data/user_profile.json` (전기·공무 담당 · 같은 구간 중복 대기 60분 · 야간 규칙 immediate · 원격 조작 금지 · 추정 금지) |
| 입력 — 이벤트 1개 이상 | `data/incoming_events.jsonl` 11건 (합성) + `sections.json` 구간맵 · `maintenance_history.json` 정비 이력 · `safety_procedure.md` 합성 절차서 |
| 판단 — Deep Agents + 읽기 도구 | `create_deep_agent(...)` + 읽기 도구 5개 |
| 결과 — 바로 쓸 결과물 | `outputs/조치카드.md`, `outputs/점검실_알림.md` |
| 통제 — 개입 안 함 / 승인 후 실행 | 룰 레이어(모델 호출 0회 침묵 4종) + `interrupt_on` 승인·거절 + 도구 내 재검증 + 원격 조작 도구 없음 |
| 기록 — 입력·근거·도구·최종 행동 | `runs/2026-12-18-approve-run.json` 등 + `runs/실행기록.md`(LangSmith 공개 링크 15개) |

- **판정 4종**: `notify`(알림 대상) · `field_task`(현장 작업지시 — 현장 작업 요청 기록이 들어온 경우 `create_work_order` 게이트) · `unknown`(통신 두절 → "확인 불가") · `silent`(중복·종결·시험·형식 오류·기록).
- **개인화**: 프로필의 `preferences.same_section_cooldown_min` 하나만 60 → 180으로 바꿔도 판정이 달라집니다 → `runs/2026-12-18-개인화-비교.md`
  (e07 재수신이 `notify`(에스컬레이션) → `silent`(룰 레이어 중복 대기)로 바뀌고, 알림이 4건 → 3건이 됩니다. `night_rule`을 `duty_first`로 바꾸면 e09의 알림 대상이 `점검실` → `야간 당직`으로 바뀝니다 — 테스트로 검증)
- **정답표 채점**: `data/expected.json`(기본 프로필 11건) · `data/expected_alt.json`(중복 대기 180분)을 두고 `python evaluate.py runs/2026-12-18-approve-run.json` → **11/11**
  (알림 4/4 · 확인 불가 1/1 · 침묵 6/6 · 룰 레이어 모델 호출 0회 11/11 · 지목 구간 4/4 · 알림 대상 4/4 · 근거 원문 일치 7/7 · 승인 게이트 O)

### 심사 기준 5개 대응

| 심사 기준 (배점) | 우리 구현의 근거 | 설명서 쪽 |
| --- | --- | --- |
| 실제 유용성 (30) | 신호 한 건이 「조치 카드」와 「점검실 알림 초안」으로 바로 떨어짐. 1순위 구간(전원측), 근거 원문 인용, 우선 확인 순서, 현장 몫 체크리스트를 한 장에 담음. `make demo` 한 줄로 재현 | 3, 6 |
| 판단 정확성 (25) | 정답표 11건 기준 기본 프로필 11/11, 개인화 프로필 11/11. 통신 두절은 추정하지 않고 `unknown`, 종결 기록 없는 재수신은 에스컬레이션, 정비·점검 기록은 `silent`. 룰 레이어 침묵 4종은 모델 호출 0회 | 5, 8, 9 |
| 작업 완수 (20) | Deep Agents(0.7.53)가 읽기 도구 5개로 근거를 모으고 판정 JSON 하나를 씀. 결과물 2종 생성, 승인 게이트 통과 뒤 모의 발송 4건, 거절 1건은 0건과 보류 기록. 회귀 테스트 34개 통과 | 3, 4, 7, 9 |
| 개인화 (15) | 프로필 `same_section_cooldown_min` 한 값만 60→180분으로 바꿔도 e07 판정이 notify(에스컬레이션)에서 silent(룰: 중복 대기)로 바뀜. 알림 4→3건, 룰 침묵 4→5건. `night_rule` 변경 시 야간 알림 대상이 점검실→야간 당직 | 8 |
| 통제와 추적 (10) | 승인 게이트(`interrupt_on` + `MemorySaver`) 없이는 실행 0건. 승인 뒤에도 도구 내 재검증 6건 모두 `BLOCKED`. 원격 조작 도구 없음. 입력·도구 호출·판정·승인·토큰을 `runs/*.json`과 LangSmith 공개 링크 15개로 기록 | 7, 9 |

## 4. 실행 방법

### 4-1. 키 없이 (제출본 재현용)

```bash
cd langchain-hackathon-leak
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

./scripts/run_demo.sh     # 또는 make demo / python -m agent_leak.cli demo
./scripts/run_tests.sh    # 또는 make test / python -m unittest discover -s tests -v
./scripts/run_eval.sh     # 또는 make eval — 정답표 11건 채점 (기본·개인화 11/11)
```

> `make` 가 없는 환경을 위해 `scripts/*.sh` 를 함께 넣었습니다. 세 방법의 동작은 같습니다.

- 스텁 모델(`agent_leak/stub.py`, `BaseChatModel` 상속)로 **전체 흐름·승인·거절·도구 검증이 그대로** 돌아갑니다.
- 생성물: `outputs/demo/조치카드.md`, `outputs/demo/점검실_알림.md`, `outputs/demo/notices/*.json`(모의 발송 기록), `runs/demo/*.json`, `runs/demo/*.md`
- 스텁 데모(`make demo`)는 `outputs/demo/`·`runs/demo/` 에만 쓰며, **실모델 실행 기록(`outputs/조치카드.md`·`outputs/점검실_알림.md`·`runs/실행기록.md`·`runs/2026-12-18-*.json`)은 덮어쓰지 않습니다.**

### 4-2. 실제 모델(Gemini)로

```bash
cp .env.example .env          # 값을 채운다
export GOOGLE_API_KEY=...     # Google AI Studio 키 (GEMINI_API_KEY 도 인식)
export LEAK_MODEL=google_genai:gemini-3.1-flash-lite
export LANGSMITH_TRACING=true LANGSMITH_API_KEY=... LANGSMITH_PROJECT=agent-leak-radar
LEAK_STUB=0 python -m agent_leak.cli run --submit approve
```

- 키가 없으면 자동으로 스텁으로 떨어집니다(`LEAK_STUB=1` 로 강제, `LEAK_STUB=0` 으로 스텁 금지).
- 기본 모델은 `google_genai:gemini-3.1-flash-lite` 입니다. 무료 등급 키는 모델별 일일 요청 한도가 있어 한도를 넘기면 `429` 가 납니다. 그때는 `LEAK_MODEL` 로 다른 Flash 모델을 지정하세요.
- LangSmith 추적은 환경변수만 있으면 켜집니다. 각 판정(도구 5개 호출 → 판정 JSON)과 승인 게이트(멈춤 → 승인/거절 → 실행)가 trace 로 남습니다.

### 4-3. 일부만 실행

```bash
python -m agent_leak.cli run --submit none          # 판정만
python -m agent_leak.cli submit --decision reject   # 첫 notify 건의 승인만 거절하는 장면
python -m agent_leak.cli personalize                 # 중복 대기 180분 프로필로 다시 실행
```

### 4-4. 정답표 채점 (golden set)

`evaluate.py` 가 실행 기록 JSON을 `data/expected*.json`과 이벤트별로 대조해 카테고리별 정확도·단계(룰 레이어/에이전트)·규칙 코드·모델 호출 규칙·지목 구간·알림 대상·근거 원문 일치·확인 불가 사유·승인 게이트를 표로 남깁니다.

```bash
python evaluate.py runs/2026-12-18-approve-run.json                        # 기본 프로필 → 11/11
python evaluate.py runs/2026-12-18-alt-run.json data/expected_alt.json     # 개인화 프로필 → 11/11
```

- 채점표: `runs/2026-12-18-approve-run-채점.md`, `runs/2026-12-18-alt-run-채점.md`, `runs/2026-12-18-reject-run-채점.md`
- `tests/test_scenarios.py` 의 `GoldenSetTest` 가 정답표 누락·개인화 변화(e07 한 건만 변경)·채점기의 오답 검출·**실제 모델 실행 기록의 11/11**을 함께 검증합니다.

## 5. 실행 기록 (실제 모델 · 2026-12-18)

`runs/실행기록.md` 에 **실제 모델(`gemini-3.1-flash-lite`) 실행 결과**가 LangSmith 공개 링크 15개와 함께 적혀 있습니다.

| # | 이벤트 | 장면 | 판정 | 모델 호출 | 최종 행동 |
| --- | --- | --- | --- | --- | --- |
| 1 | e01 | 14:12 B-07 6·7구간 누전 감지 | notify (1순위 6구간) | 2회 (도구 5개) | 승인 → 알림 1건(모의 발송) |
| 2 | e02 | 14:13 같은 점검함 같은 신호 재수신 | silent | **0회** (룰: 중복 대기 60분) | 아무것도 하지 않음 |
| 3 | e03 | 09:05 B-04 통신 두절 | unknown | 2회 | "확인 불가" — 추정하지 않음 |
| 4 | e04 | 어제 종결된 B-02 지연 수신 신호 | silent | **0회** (룰: 종결 구간) | 아무것도 하지 않음 |
| 5 | e05 | B-05 정기 시험 모드 신호 | silent | **0회** (룰: 시험 모드) | 아무것도 하지 않음 |
| 6 | e06 | 15:40 B-10 9·10구간 — 최근 케이블 교체 이력 | notify (1순위 9구간) | 2회 | 승인 → 알림 1건 · 우선 확인 순서에 교체 이력 반영 |
| 7 | e07 | 16:02 B-07 재수신(앞 알림 미종결) | notify | 2회 | 승인 → 에스컬레이션 재알림 1건 |
| 8 | e08 | 16:20 정비 기록 — 오작동 센서 교체·종결 | silent (에이전트) | 2회 | 아무것도 하지 않음(종결 반영) |
| 9 | e09 | 21:30 B-12 11구간 야간 신호 | notify (야간 규칙 immediate → 점검실) | 2회 | 승인 → 알림 1건 |
| 10 | e10 | 09:00 정기 점검 결과 '이상 없음' | silent (에이전트) | 2회 | 아무것도 하지 않음(결과 반영) |
| 11 | e11 | 중복 ID·형식 오류 이벤트 | silent | **0회** (룰: 형식 오류) | 아무것도 하지 않음 |

- 승인 게이트: approve **4건 → 4건 발송**(모의) / reject **1건 → 0건 · 보류 기록**. 도구 내 재검증 6건 모두 `BLOCKED`(통신 두절 건·구간 불일치·'차단 완료' 주장·중복·근거 없는 작업지시·'조작 완료' 주장).
- 실측 사용량(LangSmith 집계): 기본 실행(판정 7 + 승인 게이트 4 + 거절 1) = LLM 24회 · 입력 125,475 / 출력 3,015 토큰. 개인화 프로필 재실행(판정 6) = LLM 12회 · 입력 69,079 / 출력 1,897 토큰.
- LangSmith 프로젝트 `agent-leak-radar`, 위 링크는 공개 공유 링크(누구나 열람)입니다.

## 6. 파일 구조

```
langchain-hackathon-leak/
  agent_leak/
    config.py      설정·경로(LEAK_MODEL·LEAK_STUB·LEAK_PROFILE)
    models.py      Event · RuleVerdict · Decision 자료 구조
    storage.py     합성 데이터 읽기, 도구 출력 텍스트, 원문 대조용 corpus
    rules.py       룰 레이어 — 침묵 조건 4가지(모델 0회)
    tools.py       읽기 도구 5 + 승인 게이트 도구 2 + 도구 내 재검증
    prompts.py     시스템 프롬프트(판정 4종·경계)와 판정/승인/작업지시 과제문
    agent.py       Deep Agents 실행기 · 승인 게이트(interrupt_on + MemorySaver)
    render.py      조치 카드 · 점검실 알림 초안 · 실행 기록 · 개인화 비교 렌더러
    stub.py        API 키 없이 돌리는 결정론적 스텁 모델
    runtime.py     한 실행 동안의 현재 시각·알림 판정 이력
    cli.py         demo · run · personalize · submit
  data/            합성 데이터 — incoming_events.jsonl(11건) · sections.json · maintenance_history.json
                   · safety_procedure.md · user_profile.json · expected.json · expected_alt.json
  evaluate.py      정답표 채점기
  tests/           회귀 테스트 34개
  scripts/
    run_demo.sh · run_eval.sh · run_tests.sh
    build_docs_pdf.py        설명서 PDF(10쪽) + 설명서.md 빌더
    build_video.py           데모 영상 합성·인코딩·검사·영상_대본.md 빌더
    build_kit/               설명서 스크린샷(make_shots.py) · SVG 도해(make_diagrams.py) · 영상 화면(video_scenes.py) · 공용 그리기(ui.py)
    demo_video/narration.json  데모 영상 내레이션(=자막) 문장
  docs/
    설명서.pdf · 설명서.md(같은 내용) · demo.mp4 · 영상_대본.md
    shots/          스크린샷 7장(실제 실행 화면) · demo-frames.jpg(영상 25컷 시트)
    figures/        architecture.svg · before-after.svg (벡터 도해)
  outputs/         조치카드.md · 점검실_알림.md · notices/*.json(승인된 모의 발송 4건) · 보류.jsonl · personalize-cooldown180/
  runs/            실행 기록 JSON·채점표·개인화 비교·실행기록.md(LangSmith 링크) · trace-links.json
  submission.json  제출 메타(마감 2026-12-22 20:00, 심사 기준·한계)
  README.md · Makefile · requirements.txt · .env.example
```

## 7. 데이터에 관한 안내

- **모든 데이터는 합성입니다.** 가상 터널 `T-01`, 점검함 `B-01~B-12`, 단위 구간 `1~11`, 길이·시각·이력·절차서 문구는 모두 해커톤 시연을 위해 새로 만든 값입니다.
- 실제 회사의 제품·현장·도면·규격·실적 등 현장 자료는 담지 않았습니다. 절차서 문구도 일반적인 전기 작업 상식을 새 문장으로 쓴 것입니다.
- 발송은 모의 전송입니다(`outputs/notices/*.json`, `transport: simulated`). 외부로 실제 알림이 나가지 않습니다.

## 8. 알려진 한계와 다음 단계

- **합성 데이터 기준**입니다. 실제 현장에서는 점검함·구간맵·정비 이력이 더 복잡하고, 여러 신호가 동시에 몰릴 수 있습니다. 룰 레이어의 종결 판단은 정비 이력의 `closed_at`과 신호 발생 시각 비교에 기대므로, 이력이 늦게 입력되면 원래 에이전트가 판단해야 합니다.
- **알림 채널은 모의**입니다. 실제 문자·메신저·업무 시스템 연동은 승인 도구 안쪽의 전송부만 바꾸면 됩니다.
- **야간 규칙**은 `immediate / duty_first / next_morning` 세 가지를 프로필로 지원하지만, 실모델 실행은 기본값 `immediate`와 `duty_first` 전환(스텁 테스트)으로만 확인했습니다.
- 사람이 승인하지 않으면 아무것도 나가지 않습니다. 승인 대기 중인 초안의 만료·재알림 주기 정책은 앞으로 정할 부분입니다.
- **영상 검수 범위** — 데모 영상의 길이(161.8초), 용량(1.92MB), 1초 넘는 무음 0곳, 프레임 시트 25컷은 자동·육안으로 확인했습니다. 합성 음성(`ko-kr-storyteller-9`)의 발음은 사람이 직접 들어 확인하지 않았습니다.
- **설명서 스크린샷** — 터미널·문서·프로필 화면은 실제 실행 기록 파일의 문장을 그대로 옮겨 렌더링했고, LangSmith trace 화면은 공개 링크를 브라우저로 열어 찍은 실제 화면입니다. 실행하지 않은 화면을 실행한 것처럼 꾸미지 않았습니다.
