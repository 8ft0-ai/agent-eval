FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY mini_pytest.py grade_inside.py /grade/
RUN chmod -R a+rX /grade
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python3", "/grade/grade_inside.py"]
