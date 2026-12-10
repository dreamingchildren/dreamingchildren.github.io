#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
봉담꿈꾸는아이들어린이집 홈페이지 - 입소 대기 인원 자동 업데이트

스쿨인(school.kbizin.com)의 어린이집 페이지에서 대기 인원을 읽어
index.html의 숫자와 기준일을 바꿔 쓴다. 원 출처는 보건복지부
어린이집 정보공개포털이고, 스쿨인이 매일 다시 받아 간다.

페이지 구조가 바뀌어 숫자를 못 찾으면 아무것도 고치지 않고 오류로 끝난다
(깃허브가 실패 알림 메일을 보내 준다).
"""
import datetime
import json
import re
import sys
import time
import urllib.error
import urllib.request

URL = "https://school.kbizin.com/daycare/gyeonggi/hwaseongsi-hyohaenggu/bongdamkkumkkuneunaideul"
HTML_FILE = "index.html"
JSON_FILE = "waiting.json"
ALWAYS_SHOW = (0, 1, 2)          # 대기가 0명이어도 보여 줄 반
MAX_REASONABLE = 300             # 이보다 크면 잘못 읽은 것으로 보고 중단


HEADERS = {
    "User-Agent": "bongdam-daycare-site/1.0 (+https://dreamingchildren.github.io/)",
    "Accept": "text/html",
    "Accept-Language": "ko",
}
RETRY_CODES = (408, 425, 429, 500, 502, 503, 504)


def fetch(url, tries=4):
    """한 번에 안 될 때가 있어 간격을 두고 다시 부른다. 하루 한 번, 한 쪽만 읽는다."""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in RETRY_CODES and i < tries - 1:
                print(f"  {e.code} 응답, {60 * (i + 1)}초 뒤 다시 시도")
                time.sleep(60 * (i + 1))
                continue
            raise
        except urllib.error.URLError:
            if i < tries - 1:
                print(f"  연결 실패, {60 * (i + 1)}초 뒤 다시 시도")
                time.sleep(60 * (i + 1))
                continue
            raise


def to_text(html):
    """태그와 주석을 걷어내고 사람이 읽는 글만 남긴다."""
    html = re.sub(r"<script[\s\S]*?</script>", " ", html)
    html = re.sub(r"<style[\s\S]*?</style>", " ", html)
    html = re.sub(r"<!--[\s\S]*?-->", "", html)
    html = re.sub(r"<[^>]+>", "", html)
    return re.sub(r"\s+", " ", html)


def parse(text):
    m = re.search(r"입소를 기다리는 아이가\s*(\d+)\s*명", text)
    if not m:
        raise SystemExit("대기 인원 문장을 찾지 못했습니다. 스쿨인 페이지 구조가 바뀐 것 같습니다.")
    total = int(m.group(1))
    if total > MAX_REASONABLE:
        raise SystemExit(f"대기 인원이 {total}명으로 나와 잘못 읽은 것 같습니다. 중단합니다.")

    ages = {}
    m2 = re.search(r"입소를 기다리는 아이가[^.]*?\(([^)]*)\)", text)
    if m2:
        for am in re.finditer(r"만\s*(\d+)\s*세\s*(\d+)\s*명", m2.group(1)):
            ages[int(am.group(1))] = int(am.group(2))

    m3 = re.search(r"(\d{4}-\d{2}-\d{2})\s*기준", text) or re.search(r"반영일\s*(\d{4}-\d{2}-\d{2})", text)
    asof = m3.group(1) if m3 else datetime.date.today().isoformat()
    return total, ages, asof


def wstats_block(ages):
    rows = []
    for age in sorted(set(list(ages) + list(ALWAYS_SHOW))):
        n = ages.get(age, 0)
        label = f"대기 {n}명" if n else "대기 없이 상담 가능"
        rows.append(f'<div class="ws"><b>만 {age}세반</b>{label}</div>')
    return "\n" + "\n".join(rows) + "\n"


def apply_to_html(html, total, ages, asof):
    html, n1 = re.subn(r'(class="wnum">)\d+(<)',
                       lambda m: m.group(1) + str(total) + m.group(2), html)
    html, n2 = re.subn(r'(class="wdate">)[^<]*(<)',
                       lambda m: m.group(1) + asof + m.group(2), html)
    html, n3 = re.subn(r"(<!--WSTATS-->)[\s\S]*?(<!--/WSTATS-->)",
                       lambda m: m.group(1) + wstats_block(ages) + m.group(2), html)
    if (n1, n3) != (3, 1) or n2 != 1:
        raise SystemExit(f"index.html에서 바꿀 자리를 못 찾았습니다 (숫자 {n1}/3, 날짜 {n2}/1, 연령별 {n3}/1).")
    return html


def main():
    total, ages, asof = parse(to_text(fetch(URL)))
    print(f"대기 {total}명 / 연령별 {ages} / {asof} 기준")

    with open(HTML_FILE, encoding="utf-8") as f:
        html = f.read()
    new = apply_to_html(html, total, ages, asof)
    if new != html:
        with open(HTML_FILE, "w", encoding="utf-8") as f:
            f.write(new)
        print("index.html 갱신")
    else:
        print("index.html 그대로")

    with open(JSON_FILE, "w", encoding="utf-8") as f:
        json.dump({
            "total": total,
            "ages": {str(k): v for k, v in sorted(ages.items())},
            "asof": asof,
            "source": "보건복지부 어린이집 정보공개포털 (스쿨인 경유)",
            "url": URL,
            "checked": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    sys.exit(main())
