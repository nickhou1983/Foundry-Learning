FROM node:22-bookworm-slim AS cli
RUN npm install --prefix /opt/cli --no-audit --no-fund opencode-linux-x64-baseline@1.19.6 \
    && /opt/cli/node_modules/opencode-linux-x64-baseline/bin/opencode --version

FROM python:3.13-slim-bookworm
ENV PYTHONNOUSERSITE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=cli /opt/cli/node_modules/opencode-linux-x64-baseline/bin/opencode /usr/local/bin/opencode
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py harness.py public_web.py opencode.json ./
RUN chmod 0555 /app && chmod 0444 /app/main.py /app/harness.py /app/public_web.py /app/opencode.json
EXPOSE 8088
CMD ["python", "/app/main.py"]
