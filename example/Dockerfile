FROM python:3.15@sha256:df4a11766eb1fc814c2c6ee97f40f2b1344721187b8ba625cd4339577823c1c3

WORKDIR /usr/src/app

COPY . .

RUN pip install onepasswordconnectsdk "certifi>=2026.10.19"

CMD [ "python", "./main.py"]
