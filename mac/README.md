# jev-trader 자동 모의운영 (Mac)

매일 아침 09:23에 코인 v3.1·v2 모의 장부와 데이트레이딩 실시간 검증을 자동으로 실행하고, 끝나면 알림을 띄웁니다.
**실제 주문은 나가지 않습니다.** 거래소 계정, 개인키, 비밀번호가 필요 없습니다.

## 설치 (한 번만)
터미널(응용 프로그램 → 유틸리티 → 터미널)을 열고 두 줄을 붙여 넣으세요.

```
git clone https://github.com/hanjae9677-hub/Hanjae.git ~/jev-trader
bash ~/jev-trader/mac/install.sh
```

- `git`이 없다는 창이 뜨면 "설치"를 누르고(Xcode 명령어 도구), 끝난 뒤 첫 줄부터 다시 실행하세요.
- Python 3.11 이상이 없으면 설치 스크립트가 Homebrew로 설치합니다. Homebrew도 없으면 python.org에서 받으라는 안내가 나옵니다.
- 설치가 끝나면 첫 실행을 하고 결과 화면이 열립니다(1~2분).

## 매일 하는 일
1. v2 보수형, v3.1 안정형 장부를 실시간 시세·펀딩비로 갱신 (분할 매수는 하루 한 번)
2. 주식·원자재 데이트레이딩 규칙을 전날 하루치로 채점 (2026-11-30부터)
3. 결과 화면 `~/jev-trader-data/index.html` 갱신, 알림

맥이 잠자기 중이었으면 깨어날 때 실행됩니다. 전원이 꺼져 있던 날은 건너뛰고, 다음 실행 때 그동안의 펀딩비를 한꺼번에 반영합니다.

## 명령어
| 명령 | 하는 일 |
|---|---|
| `~/jev-trader/mac/jev status` | 마지막 결과 요약 |
| `~/jev-trader/mac/jev run` | 지금 바로 실행 |
| `~/jev-trader/mac/jev open` | 결과 화면 열기 |
| `~/jev-trader/mac/jev logs` | 실행 기록 |
| `~/jev-trader/mac/jev stop` / `start` | 자동 실행 끄기 / 켜기 |
| `~/jev-trader/mac/jev update` | 프로그램 업데이트 (매 실행 때도 자동 확인) |
| `~/jev-trader/mac/jev uninstall` | 자동 실행 제거 (장부는 남김) |

## 파일 위치
- 프로그램: `~/jev-trader`
- 장부와 기록: `~/jev-trader-data` (`paper/`, `paper3/`, `fwd/`, `history.json`, `logs/`)

## 위험 한도
장부의 총 낙폭이 5%를 넘거나 하루 손실이 2%를 넘으면 그 장부는 자동으로 멈추고, 결과 화면과 알림에 표시됩니다.
자동으로 다시 켜지지 않습니다. 장부를 검토한 뒤에만 재개하세요.
