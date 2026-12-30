# syntax=docker/dockerfile:1
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /lab
COPY lab/pom.xml ./
COPY lab/src ./src
RUN --mount=type=cache,target=/root/.m2 mvn -B -ntp package

FROM eclipse-temurin:21-jre AS orders
WORKDIR /orders
COPY --from=build /lab/target/orders.jar ./orders.jar
USER 10001:10001
ENTRYPOINT ["java","-Xmx384m","-jar","orders.jar","--server.address=0.0.0.0"]

FROM node:24-bookworm-slim AS frontend
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-trixie AS console
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TRACEPILOT_DB=/data/jobs.sqlite3 HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends git openjdk-21-jdk-headless \
    && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 app && install -d -o app -g app /data
COPY pyproject.toml README.md LICENSE ./
COPY tracepilot ./tracepilot
RUN python -m pip install --no-cache-dir .
COPY --from=frontend /web/dist ./frontend/dist
COPY --from=build /lab/target/junit.jar ./lab/target/junit.jar
COPY lab/src/main/java/dev/tracepilot/OrderService.java ./lab/src/main/java/dev/tracepilot/
COPY lab/verification/OrderContract.java ./lab/verification/
USER app
CMD ["python","-m","uvicorn","tracepilot.api:app","--host","0.0.0.0","--port","8010"]
