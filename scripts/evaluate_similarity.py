import asyncio
import sys

from app.clients import postgres
from app.signals import service


async def main() -> None:
    """참고 사례 검색 평가를 한 번 돌리는 진입점"""
    async with postgres.transaction() as session:
        result = await service.run_similarity_evaluation(session)

    if result is None:
        sys.stdout.write("평가 데이터가 10건보다 적어 평가하지 않았습니다.\n")
        return None

    sys.stdout.write(
        f"학습 {result['n_train']} / 평가 {result['n_test']}: 정확도 {result['accuracy']:.3f}, "
        f"양성 정밀도 {result['positive_precision']:.3f}, 양성 재현율 {result['positive_recall']:.3f}, "
        f"무관 재현율 {result['irrelevant_recall']:.3f}\n"
    )
    return None


if __name__ == "__main__":
    asyncio.run(main())
