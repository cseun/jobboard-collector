# 로컬 이미지 공고 OCR 검수

2026-11-29 로컬 작업에서 관련 있는 활성 사람인 이미지 공고 146건의 원본 253장(해시 기준 고유 이미지 240장)을 PC의 `work/saramin_image_backlog/images/`에 저장했다. 각 원본의 주소·크기·SHA-256은 `collection.json`에 기록했다. 원본과 OCR 결과는 공개 Git 저장소에 포함하지 않는다.

`work/saramin_image_backlog/review_all.html`은 253장을 순서대로 살펴보는 로컬 페이지다. 원본 옆에서 Tesseract 기본 결과를 확인하고, 모델 비교를 진행한 공고는 RapidOCR 결과도 볼 수 있다. 글자가 있는 이미지 4장에서 기본 Tesseract 결과가 비어 있어 다른 레이아웃·전처리와 RapidOCR 결과를 별도 저장했다. **OCR 결과는 아직 정답으로 검증되지 않았으며 공고 필드나 운영 DB에 입력하지 않았다.**

## 정답 작성과 평가

1. PC에서 `review_all.html`을 브라우저로 연다. 상단 목록에서 이미지를 골라 원본의 **모든 글자**를 오른쪽 정답 칸에 적는다. 직무와 관계없는 문구, 아이콘 옆 글자, 회사 소개도 포함한다.
2. `정답 TXT 다운로드`로 나온 `<공고ID>_<이미지번호>.txt`를 `work/saramin_image_backlog/truth/<공고ID>/<이미지번호>.txt`로 저장한다. 샘플 860·810·765부터 작성하면 기존 모델·분할 설정을 바로 비교할 수 있다.
3. `python -m scripts.ocr_lab evaluate --root work/saramin_image_backlog --split tune`으로 Tesseract 설정별 CER·WER와 누락·추가 문자를 확인한다. `work/compare_pilot_ocr.py`는 RapidOCR과 Tesseract의 샘플 3장 점수를 나란히 낸다(`rapidfuzz` 필요). 홀드아웃 765는 설정을 고정한 뒤 한 번 평가한다. 정답 텍스트가 없으면 정확도 수치를 낼 수 없다.
4. 글자 인식이 충분할 때 별도의 **항목 분류 정답군**을 작성한다. 업무·필수·우대·복지·전형의 원문 구간을 표시하고 분류 정확도를 평가한다. OCR 오류와 항목 분류 오류는 섞어 계산하지 않는다.

## PC에서 기본 OCR 다시 실행

프로젝트 루트의 PowerShell에서 다음 명령을 실행한다. `--resume`은 이미지 해시와 이전 실행의 성공 여부가 같을 때 해당 출력을 건너뛴다.

```powershell
$env:PYTHONPATH = 'api'
$env:PATH = 'S:\Sangong\portfolio\work\ocr_lab_tesseract\runtime\Library\bin;' + $env:PATH
$env:TESSDATA_PREFIX = 'S:\Sangong\portfolio\work\ocr_lab_tesseract\runtime\share\tessdata'
.\work\test_venv\Scripts\python.exe -m scripts.ocr_lab run --root work\saramin_image_backlog --engines tesseract --presets model_native --psms 3 --lang kor+eng --resume --split all
```

초기 전수 실행은 253장 모두 출력 파일을 만들었고 실행 오류는 0건이었다. 4장은 기본 결과가 빈 문자열이었다. 이는 **글자를 모두 읽었다는 의미가 아니다.** 이미지별 정답을 작성하고 누락된 글자·기호를 대조해야 한다.

## 사용자 확인 문구 3장 대조

사용자가 2026-11-29에 이미지 3장의 주요 문구를 적어 주었다. `work/saramin_image_backlog/partial_labels.json`에 이미지별로 저장했고 `partial_label_check.json`에 모델별 **정확한 문구 포함 여부**를 기록했다. 이 목록은 사진 안 작은 간판·로고의 글자까지 전사한 정답은 아니므로 CER·WER 대신 문구 확인률만 표시한다. 중복 회사명은 2회 출현으로 센다. 비교할 때 공백만 무시했다.

| 이미지 | 확인 문구 | 기본 Tesseract | 가장 많이 찾은 시험 결과 |
| --- | ---: | ---: | ---: |
| 제이엘티 근무환경 1017/4 | 3개 | 0개 | RapidOCR 3개 |
| 화신이앤엘 근무환경 1369/5 | 7개 | 0개 | 전체 이미지에서는 Tesseract 대비 강화·2배 확대 4개; 글자 영역을 각각 잘라 읽으면 6개 |
| 미라클에이지아이 표지 950/1 | 3개 | 0개 | 수동 영역·언어 분리로 회사명 2개와 제목을 읽음 |

제이엘티 원본에는 사용자 목록 외에 제목 `근무환경`도 보인다. 화신이앤엘 카페테리아 표기는 사용자가 `휴계공간`이라고 적었지만 원본 캡션을 확대하면 **`휴게공간`**이다. 정답 파일에는 원본 표기를 사용했다. 두 이미지의 사진 내부에도 작은 글자가 있으므로 이 결과를 ‘전체 글자 100%’로 판정하지 않는다. 미라클에이지아이의 채용 제목은 영역을 잘라도 일부 글자를 틀리게 읽었다. 세 이미지 모두 OCR 결과를 공고 필드에 자동 입력하지 않았다.

화신이앤엘의 7개 문구는 `work/test_caption_crops.py`에서 이미지별 좌표를 **수동으로 지정해** Tesseract PSM6/7로 다시 읽었다. `휴게공간`을 `휴계공간`으로 잘못 인식한 1개를 빼면 6개를 정확히 찾았다. 이는 작은 캡션에 적절한 크기로 자르면 성능이 높아진다는 근거지만, 다른 공고에도 같은 좌표를 적용할 수 있다는 검증은 아니다. 다음 시험에서는 자동 글자 영역 탐지로 동일한 성능이 나오는지 확인한다.

미라클에이지아이 표지는 상단·하단 회사명 영역을 각각 자르면 Tesseract가 회사명을 읽었다. 제목 줄에서 영문 `AISW`를 따로 잘라 영어 모델로 읽고 한글 부분을 한국어 모델로 읽으면 제목이 복원된다. 영역과 언어 경계는 사람이 지정했다. 이 방식으로 시험 이미지의 지정 문구를 복원할 수 있다는 사실과, 전량 자동 OCR이 성공했다는 판정은 구분한다.
