# TRACE headless: the telemetry engine and the LAN web dashboard in a container (no window, no sound).
#
#   docker build -t trace-gt7 .
#   docker run --rm --network host -e GT7_PS_IP=192.168.1.20 -v trace-laps:/data trace-gt7
#
# Then open http://<this machine>:8080 on a phone or PC on the same network; the login code is in `docker logs`.
# --network host works on Linux. On Docker Desktop (Windows/macOS) host networking is limited; publish the ports instead:
#   docker run --rm -p 8080:8080 -p 33740:33740/udp -e GT7_PS_IP=192.168.1.20 -v trace-laps:/data trace-gt7
# Not yet tested against a real console from inside a container.
FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

# Laps and settings live in one volume. TRACE keeps them under the home folder (~/TRACE).
ENV HOME=/data PYTHONUNBUFFERED=1
RUN mkdir -p /data && useradd --create-home --home-dir /data --uid 1000 trace && chown -R trace /data
USER trace
VOLUME /data

EXPOSE 8080/tcp 33740/udp
ENTRYPOINT ["gt7telem-serve"]
