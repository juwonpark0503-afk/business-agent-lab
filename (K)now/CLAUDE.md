# KNOW 프로젝트 안내

화장대 중복 체크 & 자산 관리 웹앱 (FastAPI + SQLite + 바닐라 JS). 모든 화면 문구는 한국어.

## "열어줘" 요청
사용자가 앱을 열어 달라고 하면 `./open.sh`를 실행한다. 서버가 꺼져 있으면 켜고 브라우저를 연다.
서버는 백그라운드로 계속 돌아간다. 끄려면 `pkill -f "python run.py"`.

## 명령
- 서버 실행(직접): `.venv/bin/python run.py` → http://localhost:8000
- 테스트: `.venv/bin/python -m pytest -q`
