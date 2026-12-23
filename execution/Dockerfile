FROM node:24.21.0-bookworm@sha256:3d27e5c11e5786e309ec3e03f93ae536eb36e6e5eb3714d5eb3300a36157add0 AS node
FROM python:3.11-bookworm@sha256:726d304906fa5eb468e5531e366548d1903286352f5adb54ef508ac01fbd80c6
COPY --from=node /usr/local/bin/node /usr/local/bin/node
ENV LOOPX_USAGE_PING=0 PYTHONDONTWRITEBYTECODE=1
ADD deps.tar /usr/local/lib/python3.11/site-packages/
RUN chmod -R a+rX /usr/local/lib/python3.11/site-packages && mkdir /out && chown 1000:1000 /out
WORKDIR /app
ADD source.tar ./
COPY submit.py paths.json /input/
RUN python -c "import json,os,pathlib; paths=json.load(open('/input/paths.json')); [os.chown(p,1000,1000) for f in paths for p in (f,pathlib.Path(f).parent,'.')]"
COPY history.jsonl /input/
RUN chmod -R a+rX /input
