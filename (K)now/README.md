# KNOW (노우)

화장대 중복 체크 & 자산 관리 웹앱. (소개·실행 방법·알고리즘 설명은 8단계에서 채운다.)

## 글꼴

`static/fonts/`에 웹용 파일(woff2/woff)을 두고 `static/fonts/fonts.css`로 불러온다.
미리보기: 서버 실행 후 http://localhost:8000/font-preview.html

한글 11,172자 + 영문·숫자·기본 기호만 남기도록 줄였고(한자 등 제외), 굵기는 400/700만 둔다.
아래 라이선스는 각 배포처에서 확인했다.

| 글꼴 | 라이선스 | 출처 |
|---|---|---|
| Pretendard | OFL 1.1 | npm `pretendard` 1.3.9 (원본 woff2) |
| Noto Sans KR | OFL 1.1 | google/fonts 저장소 `ofl/notosanskr` (가변, 줄임) |
| SUIT | OFL 1.1 | github.com/sun-typeface/SUIT (원본 woff2) |
| 스포카 한 산스 네오 | OFL 1.1 | github.com/spoqa/spoqa-han-sans `Subset/SpoqaHanSansNeo` (원본) |
| 나눔스퀘어 네오 | 나눔 글꼴 라이선스(상업적 사용 허용) | hangeul.naver.com 웹폰트 (원본 woff) |
| IBM Plex Sans KR | OFL 1.1 | google/fonts `ofl/ibmplexsanskr` (줄임) |
| 고운돋움 | OFL 1.1 | google/fonts `ofl/gowundodum` (줄임, 400만) |
| 지마켓 산스 | OFL 1.1 (공식 사이트 안내) | corp.gmarket.com/fonts, TTF를 woff2로 변환·줄임. Medium을 400으로 사용 |
| 마루부리 | 나눔 글꼴 라이선스(상업적 사용 허용) | hangeul.naver.com 웹폰트 (원본 woff2) |
| 고운바탕 | OFL 1.1 | google/fonts `ofl/gowunbatang` (줄임) |

글꼴 선택 후 쓰지 않는 글꼴 파일은 지운다.
