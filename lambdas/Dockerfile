FROM public.ecr.aws/lambda/python:3.14

ENV POETRY_VIRTUALENVS_CREATE=false

COPY pyproject.toml poetry.lock ./
RUN pip install --no-cache-dir poetry==2.5.1 && poetry install --only main --no-interaction --no-ansi --no-root

COPY app ./app
COPY lambdas ./lambdas

CMD ["lambdas.load.handler"]
