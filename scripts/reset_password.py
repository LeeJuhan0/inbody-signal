import argparse
import asyncio
import getpass
import sys

from app.auth import service
from app.clients import postgres


async def main() -> None:
    """비밀번호 초기화 명령줄 진입점"""
    parser = argparse.ArgumentParser(description="계정의 비밀번호를 바꾸고 로그인된 기기를 모두 끊는다.")
    parser.add_argument("login_id", help="로그인 아이디")
    arguments = parser.parse_args()
    password = getpass.getpass("새 비밀번호 (8~128자): ")
    async with postgres.transaction() as session:
        await service.reset_password(session, arguments.login_id, password)
    sys.stdout.write("비밀번호를 바꿨습니다. 다시 로그인해야 합니다.\n")
    return None


if __name__ == "__main__":
    asyncio.run(main())
