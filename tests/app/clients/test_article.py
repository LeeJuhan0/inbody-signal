import asyncio
from datetime import date

import pytest

from app.clients import article

_HTML = """<html><head><title>사이트 제목</title>
<meta property="og:title" content="횡성 치유의 숲 조성 - 예시일보">
<meta property="og:site_name" content="예시일보">
<meta property="article:published_time" content="2026-07-05T09:30:00+09:00">
<script>var tracking = "본문이 아닌 스크립트 글자가 아주 길게 들어 있어도 본문에 넣지 않는다";</script></head>
<body><nav><p>메뉴에 있는 글자는 길어도 본문이 아니므로 넣지 않는다 넣지 않는다</p></nav>
<div id="article">횡성군은 총사업비 48억 원을 들여 치유의 숲을 조성한다고 밝혔다.<br>
오는 8월 준공이 목표이며 치유센터에는 체성분 측정실이 들어선다.</div>
<p>짧은 글</p></body></html>"""


def test_meta와_본문_덩어리에서_제목_언론사_발행일_본문을_읽는다():
    parsed = article.parse(_HTML)

    assert (parsed.title, parsed.publisher, parsed.published_at) == ("횡성 치유의 숲 조성", "예시일보", date(2026, 7, 5))
    assert parsed.body == (
        "횡성군은 총사업비 48억 원을 들여 치유의 숲을 조성한다고 밝혔다.\n"
        "오는 8월 준공이 목표이며 치유센터에는 체성분 측정실이 들어선다."
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:8000/admin",
        "http://localhost/",
        "http://10.213.0.5/",
        "http://[::1]/",
        "file:///etc/passwd",
    ],
)
def test_내부_주소나_http가_아닌_주소는_연결하지_않고_실패한다(url: str):
    with pytest.raises(article.ArticleFetchError):
        asyncio.run(article.fetch(url))
