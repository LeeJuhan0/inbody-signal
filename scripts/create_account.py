import argparse
import asyncio
import getpass
import sys

from app.auth import service
from app.clients import postgres


async def main() -> None:
    """계정 생성 명령줄 진입점"""
    parser = argparse.ArgumentParser(description="로그인 계정을 만든다. 비밀번호는 실행 중에 입력받는다.")
    parser.add_argument("login_id", help="로그인 아이디 (1~50자)")
    parser.add_argument("name", help="이름 (1~50자)")
    parser.add_argument("--admin", action="store_true", help="관리자 권한으로 만든다")
    arguments = parser.parse_args()
    password = getpass.getpass("비밀번호 (8~128자): ")
    async with postgres.transaction() as session:
        user_id = await service.create_account(session, arguments.login_id, arguments.name, password, arguments.admin)
    sys.stdout.write(f"계정을 만들었습니다. userId={user_id}\n")
    return None


if __name__ == "__main__":
    asyncio.run(main())
