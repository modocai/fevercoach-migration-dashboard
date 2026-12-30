# 공개 시험 사이트의 화면·SEO 검수

이슈 상태는 기존 GitHub 수집기가 갱신합니다. 화면 캡처와 SEO 비교는 Wix와 공개 시험 사이트를 직접 읽어 만든 별도 기록입니다. 각 항목에 표시된 UTC 시각을 기준으로 해석합니다. 이전 콘텐츠 비교 점수와 원본 보고서는 그대로 열람할 수 있습니다.

## 화면

같은 Chrome에서 Wix와 시험 사이트를 나란히 비교합니다. 모바일은 Pixel 7 에뮬레이션 390×844, PC는 1440×900입니다. 홈은 첫 화면, 이미지 글은 첫 본문 이미지, 영상 글은 영상 영역, 공통 헤더와 푸터는 영어 홈에서 비교합니다. 게시한 모바일 이미지 쌍은 브라우저 반올림으로 생기는 한 픽셀 차이를 제거하려고 같은 389×843 영역으로 잘랐습니다. PC 이미지 쌍은 공개 페이지 용량에 맞춰 같은 비율로 줄였습니다. 썸네일·영상 자리만으로 재생 성공을 판정하지 않습니다.

검수할 공개 경로와 기기별 판정은 `data/visual-review.json`에 있습니다. 고정 표본을 바꾸면 이전 검수 결과와 날짜를 재사용하지 마세요. 다음 명령으로 비교용 원본 캡처를 새 로컬 폴더에 모읍니다. Playwright 설치 경로와 Chrome 실행 경로는 기존 브라우저 검사와 같은 환경변수로 지정할 수 있습니다.

```sh
node scripts/capture_visual_review.cjs /tmp/fevercoach-review-new
python3 scripts/pair_visual_review.py /tmp/fevercoach-review-new /tmp/fevercoach-review-pairs
```

두 번째 명령은 Pillow를 사용해 같은 크기의 이미지 쌍과 시각 목록을 만듭니다. 각 이미지를 열어 확인한 후 공개용 WebP와 해당 판정·시각을 함께 갱신합니다. 캡처만으로 기존 판정을 재확인한 것으로 처리하지 않습니다.

## SEO

`requests`와 `lxml`이 설치된 Python 환경에서 실행합니다. 첫 번째 인자는 이 측정에만 쓰는 로컬 체크포인트입니다. 같은 측정이 중단되면 이어서 실행할 수 있고, 새 측정을 시작할 때는 새 파일명을 사용합니다. 체크포인트에는 비교 중 필요한 공개 HTML 메타정보가 들어가므로 버전 관리에서 제외합니다.

```sh
python3 scripts/audit_public_seo.py /tmp/fevercoach-seo-new.jsonl docs/blog-seo-results.csv data/seo-review.json
python3 scripts/build_dashboard.py
python3 scripts/build_dashboard.py --check
```

Wix의 블로그 사이트맵, 그 글의 번역 링크, 새 사이트의 언어별 사이트맵으로 주소를 찾습니다. 새 사이트에서만 발견됐고 Wix가 명확히 404·410을 반환하는 경로는 대상에서 제외합니다. 어떤 공개 목록에도 없고 링크로도 연결되지 않은 글은 이 방법으로 발견할 수 없습니다.

CSV는 글마다 원본 공개 URL, 조회 시각, 양쪽 HTTP 결과와 항목별 판정을 기록합니다. `pass`는 통과, `fix`는 수정 필요, `unknown`은 미확인, `na`는 해당 없음입니다. 수집 실패는 성공으로 처리하지 않습니다. 주소 검사는 같은 언어와 본문 제목, 301·308 이동 여부를 봅니다. 제목만 달라 동일 글 여부가 불분명하면 미확인입니다. 검색 설명은 양쪽 모두 비어 있어도 원본과 일치합니다. 서로 다른 이미지 URL은 같은 자산인지 확인할 때까지 미확인입니다. 번역 링크는 대상 주소뿐 아니라 돌아오는 링크도 확인합니다.

Canonical은 새 사이트의 최종 경로를 운영 도메인에서 가리키고 Wix의 canonical과 일치할 때 통과입니다. 새 사이트의 canonical 자체가 잘못됐으면 수정 필요, 새 사이트의 자기 참조는 맞지만 Wix 값을 확인할 수 없으면 미확인입니다. 12월 2일 보관 CSV에는 Wix canonical 원본 값이 없어 이전 판정을 미확인으로 갱신했습니다. 당시 방식으로 계산한 판정은 [기존 Git 이력](https://github.com/modocai/fevercoach-migration-dashboard/blob/441dc07214bc08bde46633327bb1d08dc40a4f12/docs/blog-seo-results.csv)에서 확인할 수 있습니다.

최근 28일 Search Console 페이지별 클릭 자료를 확보하면 오류 주소에 우선순위를 붙입니다. 현재 제공하는 주소순 목록에는 클릭 순위를 추정한 값이 없습니다. 전환 시 운영 robots.txt·noindex를 점검하고, 전환 뒤에는 같은 주요 글의 클릭·노출을 비교합니다.
